import argparse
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


def browser_check(tunnel, port):
    with tempfile.TemporaryDirectory(prefix="ytsheet-login-") as profile:
        with subprocess.Popen([str(CHROME), "--user-data-dir=" + profile, "--no-first-run",
                               "--no-default-browser-check", "--disable-sync", "--disable-quic",
                               f"--host-resolver-rules=MAP msfukui.page:443 127.0.0.1:{port}",
                               URL + "dx3rd/"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as browser:
            try:
                print("専用ChromeでDX3rdの「ログイン」を選択し、Google認証を完了してください。")
                while True:
                    input("シート一覧に戻ったら、ログアウト前にここで Enter（中断は Ctrl+C）: ")
                    if tunnel.poll() is not None or browser.poll() is not None:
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
            finally:
                if browser.poll() is None:
                    browser.terminate()


def run(image, interactive=False):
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
        with r.tunnel(port) as tunnel:
            for system in SYSTEMS:
                if system == "_core":
                    continue
                check_tls(tunnel, port, system)
                print(system, "HTTPS and OAuth redirect OK")
            if interactive:
                browser_check(tunnel, port)
            else:
                print("Preflight only. Google login not tested.")
    finally:
        r.stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--interactive", action="store_true", help="Open Chrome for an authorized login test")
    args = parser.parse_args()
    try:
        run((Path(__file__).resolve().parents[1] / "image").read_text().strip(), interactive=args.interactive)
    except KeyboardInterrupt:
        sys.exit("Interrupted")
    except RuntimeError as error:
        sys.exit(str(error))
