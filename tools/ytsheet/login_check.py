import argparse
import re
import select
import shlex
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import rehearsal as r
from transfer import SYSTEMS

CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
URL = "https://msfukui.page/ytsheet2/"
SESSION = """
cd /srv/ytsheet2/_core/data
perl -e '
    open my $users, "<", "users.cgi" or die;
    my @ids = map { (split /<>/)[0] } <$users>;
    if (!@ids) { print "empty"; exit }
    if (@ids != 1) { print "multiple"; exit }
    open my $sessions, "<", "login_users.cgi" or die;
    while (<$sessions>) {
        if ((split /<>/)[0] eq $ids[0]) { print "active"; exit }
    }
    print "signed-out";
'
"""


def session():
    return r.remote("exec", r.NAME, "-c", "web", "--", "sh", "-ec", SESSION).decode()


def check_redirect(location, system):
    target = urlsplit(location)
    params = parse_qs(target.query)
    if (target.scheme, target.netloc, target.path) != ("https", "accounts.google.com", "/o/oauth2/v2/auth"):
        raise RuntimeError("Unexpected Google authorization endpoint")
    if params.get("redirect_uri") != [URL + system + "/oauth.cgi"]:
        raise RuntimeError("Unexpected callback URI")
    if not params.get("client_id") or "client_secret" in params or not params.get("state"):
        raise RuntimeError("Invalid authorization parameters")


def check_tls(tunnel, port, system):
    for _ in range(20):
        if tunnel.poll() is not None:
            raise RuntimeError("SSH tunnel closed")
        result = subprocess.run(["curl", "-q", "--noproxy", "*", "--max-time", "4", "-s",
                                 "--connect-to", f"msfukui.page:443:127.0.0.1:{port}",
                                 "-o", "/dev/null", "-w", "%{http_code} %{redirect_url}", URL + system + "/oauth.cgi?start=1"],
                                stdout=subprocess.PIPE)
        if result.returncode == 0 and result.stdout.startswith(b"302 "):
            check_redirect(result.stdout[4:].decode(), system)
            return
        time.sleep(1)
    raise RuntimeError("HTTPS or OAuth start failed. Do not bypass certificate checks.")


def verify_session(*processes):
    while True:
        input("シート一覧に戻ったら、ログアウト前にここで Enter（中断は Ctrl+C）: ")
        if any(process.poll() is not None for process in processes):
            raise RuntimeError("Browser or tunnel closed")
        state = session()
        if state == "active":
            print("Google login OK")
            break
        if state == "multiple":
            raise RuntimeError("Unexpected additional account")
        print("ログイン中のセッションがありません。")
    input("同じ画面でログアウトしてから Enter: ")
    if session() != "signed-out":
        raise RuntimeError("Session not cleared")
    print("Logout OK")


def phone_check(tunnel, remote_port, phone):
    import phone_proxy

    host = r.HOST.split("@")[1]
    source = Path(phone_proxy.__file__).read_text(encoding="utf-8")
    command = shlex.join(["timeout", "-k", "5", "900", "python3", "-u", "-c", source,
                          host, phone, str(remote_port)])
    ssh = ["ssh", "-tt", "-o", "ControlPath=none", "-o", "StrictHostKeyChecking=yes", r.HOST]
    with r.ssh_process(ssh + ["exec " + command]) as proxy:
        if not select.select([proxy.stdout], [], [], 20)[0]:
            raise RuntimeError("Phone proxy startup timeout")
        url = proxy.stdout.readline().strip().decode()
        if not re.fullmatch("http://" + re.escape(host) + r":[0-9]{1,5}/[0-9a-f]{12}\.pac", url):
            raise RuntimeError("Phone proxy unavailable")
        try:
            print("Android の Wi-Fi プロキシ自動設定 URL（15分間のみ有効）", url)
            print("シークレットタブで次のページを開いてください。まだログインしないでください。")
            print(URL + "dx3rd/")
            if not select.select([proxy.stdout], [], [], 300)[0] or proxy.stdout.readline().strip() != b"CONNECTED":
                raise RuntimeError("Phone did not connect to rehearsal")
            print("スマホの接続を確認しました。証明書の警告がなく、DX3rd の一覧が空なら Google ログインしてください。")
            verify_session(tunnel, proxy)
        finally:
            print("スマホのシークレットタブを閉じ、Wi-Fi プロキシを元に戻してください。")


def browser_check(tunnel, port):
    with tempfile.TemporaryDirectory(prefix="ytsheet-login-") as profile:
        with subprocess.Popen([str(CHROME), "--user-data-dir=" + profile, "--no-first-run",
                               "--no-default-browser-check", "--disable-sync", "--disable-quic",
                               f"--host-resolver-rules=MAP msfukui.page:443 127.0.0.1:{port}",
                               URL + "dx3rd/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as browser:
            try:
                print("専用ChromeでDX3rdの「ログイン」を選択し、Google認証を完了してください。")
                verify_session(tunnel, browser)
            finally:
                if browser.poll() is None:
                    browser.terminate()


def run(image, interactive=False, phone=None):
    if interactive and (not CHROME.exists() or not sys.stdin.isatty()):
        raise RuntimeError("Use Terminal on the Mac with Chrome installed")
    template = 'go-template={{if and (index .data "google-client-id") (index .data "google-client-secret")}}ready{{end}}'
    if r.remote("get", "secret", r.SECRET, "-o", template) != b"ready":
        raise RuntimeError("OAuth keys missing")
    print("OAuth Secret OK")
    manifest = r.preflight(image)
    r.launch(manifest, {"_core/users.cgi": b""})
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with r.tunnel(port) as (tunnel, remote_port):
            for system in SYSTEMS:
                if system == "_core":
                    continue
                check_tls(tunnel, port, system)
                print(system, "HTTPS and OAuth redirect OK")
            if phone:
                phone_check(tunnel, remote_port, phone)
            elif interactive:
                browser_check(tunnel, port)
            else:
                print("Preflight only. Google login not tested.")
    finally:
        r.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--android", action="store_true", help="Use a temporary Wi-Fi PAC for one Android device")
    mode.add_argument("--interactive", action="store_true", help="Open Chrome for an authorized login test")
    args = parser.parse_args()
    try:
        phone = None
        if args.android:
            from phone_proxy import phone_address
            try:
                phone = phone_address(input("Android の Wi-Fi IPv4 アドレスを入力してください: ").strip(), r.HOST.split("@")[1])
            except ValueError as error:
                parser.error(str(error))
        run((Path(__file__).resolve().parents[1] / "image").read_text().strip(), interactive=args.interactive, phone=phone)
    except KeyboardInterrupt:
        sys.exit("Interrupted")
    except RuntimeError as error:
        sys.exit(str(error))
