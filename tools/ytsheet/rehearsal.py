import argparse
import base64
import getpass
import hashlib
import io
import json
import queue
import re
import shlex
import subprocess
import sys
import tarfile
import threading
import warnings
from contextlib import contextmanager
from pathlib import Path

from transfer import SYSTEMS, check_name, decrypt, summary

HOST = "ubuntu@192.168.10.191"
NS = "pitanetes-web"
NAME = "ytsheet-rehearsal"
SECRET = "ytsheet-google-oauth"
SSH = ["ssh", "-T", "-o", "StrictHostKeyChecking=yes", HOST]
KUBECTL = ["kubectl", "-n", NS]
TRAEFIK = "traefik@sha256:1b619d8d1a5b81c0669c88bb131d09e8fbf578f5105e6d4bc516121ef7db0a09"
WEB_COMMAND = """
test -s /etc/ytsheet/google-client-id
test -s /etc/ytsheet/google-client-secret
sed 's/^Listen 8080$/Listen 127.0.0.1:8080/' /etc/apache2/ytsheet.conf > /tmp/site.conf
test "$(grep '^Listen ' /tmp/site.conf)" = 'Listen 127.0.0.1:8080'
while [ ! -f /tmp/upload-complete ]; do sleep 1; done
exec apache2 -f /tmp/site.conf -DFOREGROUND
"""
TLS_COMMAND = """
cat > /tmp/routes.yml <<'ROUTES'
tls:
  certificates:
    - certFile: /tls/tls.crt
      keyFile: /tls/tls.key
http:
  routers:
    sheets:
      rule: Host(`msfukui.page`) && PathPrefix(`/ytsheet2/`)
      service: sheets
      tls: {}
  services:
    sheets:
      loadBalancer:
        servers:
          - url: http://127.0.0.1:8080
ROUTES
exec traefik --entrypoints.private.address=127.0.0.1:8443 --providers.file.filename=/tmp/routes.yml --global.checknewversion=false
"""


def remote(*args, data=None):
    command = 'test "$(hostname -s)" = framy && kubectl get node framy painty >/dev/null && ' + shlex.join(KUBECTL + list(args))
    result = subprocess.run(SSH + [command], input=data or b"", stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL if data else None)
    if result.returncode:
        raise RuntimeError(f"Remote kubectl {args[0]} failed (exit {result.returncode})")
    return result.stdout.strip()


def credential_payload(client, secret, version=None, *, correct=False):
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client):
        raise ValueError("Invalid Google Web client ID")
    if correct and not version:
        raise ValueError("Correction requires an existing Secret")
    if (not secret and not correct) or not secret.isascii() or not secret.isprintable() or " " in secret:
        raise ValueError("Invalid client secret")
    metadata = {"name": SECRET, "namespace": NS}
    values = {"google-client-id": client, "google-client-secret": secret}
    data = {k: base64.b64encode(v.encode()).decode() for k, v in values.items()}
    if version:
        ops = [
            {"op": "test", "path": "/metadata/resourceVersion", "value": version},
            {"op": "replace" if correct else "test", "path": "/data/google-client-id",
             "value": data["google-client-id"]},
        ]
        if secret:
            ops.append({"op": "replace", "path": "/data/google-client-secret", "value": data["google-client-secret"]})
        return json.dumps(ops).encode()
    return json.dumps({"apiVersion": "v1", "kind": "Secret", "type": "Opaque",
                       "metadata": metadata, "data": data}).encode()


def compare_client():
    if not sys.stdin.isatty():
        raise ValueError("Use an interactive terminal")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        client = getpass.getpass("Active Google Web client ID (not the secret): ").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]+\.apps\.googleusercontent\.com", client):
        raise ValueError("Invalid Google Web client ID")
    stored = remote("get", "secret", SECRET, "-o", "jsonpath={.data.google-client-id}")
    if not stored:
        raise RuntimeError("Client ID missing")
    print("MATCH" if stored == base64.b64encode(client.encode()) else "MISMATCH")


def register(update, *, correct=False):
    if not sys.stdin.isatty():
        raise ValueError("Use an interactive terminal")
    if remote("get", "pod", NAME, "--ignore-not-found", "-o", "name"):
        raise ValueError("Stop the rehearsal before changing credentials")
    version = remote("get", "secret", SECRET, "--ignore-not-found", "-o",
                     "jsonpath={.metadata.resourceVersion}").decode()
    if update != bool(version):
        raise ValueError("Use register for first setup or rotate for an existing Secret")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        if correct:
            client = getpass.getpass("Correct Google Web client ID: ").strip()
            secret = getpass.getpass("Matching migration secret (Enter to keep existing): ")
        else:
            client = getpass.getpass("Existing Google client ID: ")
            secret = getpass.getpass("New migration secret: ")
    payload = credential_payload(client, secret, version, correct=correct)
    args = (["patch", "secret", SECRET, "--type=json", "--patch-file=/dev/stdin"] if update
            else ["create", "-f", "-"])
    remote(*args, "--dry-run=server", "-o", "name", data=payload)
    remote(*args, "-o", "name", data=payload)
    if correct:
        stored = remote("get", "secret", SECRET, "-o", "jsonpath={.data.google-client-id}")
        if stored != base64.b64encode(client.encode()):
            raise RuntimeError("Stored ID does not match the requested client")
        print("Client ID MATCH")
    print(f"{NS}/{SECRET} updated")


def mount(name, path, **options):
    return {"name": name, "mountPath": path, **options}


def container(name, image, uid, command, mounts):
    return {"name": name, "image": image, "command": ["sh", "-ec", command],
            "volumeMounts": mounts, "securityContext": {
                "runAsUser": uid, "runAsNonRoot": True, "readOnlyRootFilesystem": True,
                "allowPrivilegeEscalation": False, "capabilities": {"drop": ["ALL"]}},
            "resources": {"requests": {"cpu": "50m", "memory": "64Mi"},
                          "limits": {"cpu": "1", "memory": "512Mi" if name == "web" else "128Mi"}}}


def pod(image):
    if not re.fullmatch(r"ghcr\.io/[a-z0-9_.-]+/[a-z0-9_.-]+@sha256:[0-9a-f]{64}", image):
        raise ValueError("Expected immutable GHCR reference")
    mounts = [mount("settings", "/etc/ytsheet", readOnly=True), mount("tmp", "/tmp")]
    mounts += [mount("data", f"/srv/ytsheet2/{s}/data", subPath=s) for s in SYSTEMS]
    web = container("web", image, 33, WEB_COMMAND, mounts)
    web["readinessProbe"] = {"exec": {"command": ["test", "-s", "/tmp/ytsheet-httpd.pid"]},
                             "periodSeconds": 3}
    tls = container("tls", TRAEFIK, 65532, TLS_COMMAND,
                    [mount("proxy", "/tmp"), mount("certificate", "/tls", readOnly=True)])
    init = container("prepare", image, 33, "mkdir " + " ".join("/data/" + s for s in SYSTEMS),
                     [mount("data", "/data")])
    volumes = [{"name": key, "emptyDir": {"medium": "Memory", "sizeLimit": size}}
               for key, size in (("data", "128Mi"), ("tmp", "64Mi"), ("proxy", "8Mi"))]
    volumes += [
        {"name": "certificate", "secret": {"secretName": "msfukui-ingress-tls", "defaultMode": 0o440}},
        {"name": "settings", "projected": {"defaultMode": 0o440, "sources": [
            {"secret": {"name": "ytsheet-preview", "items": [
                {"key": s + ".cgi", "path": s + ".cgi"} for s in SYSTEMS if s != "_core"]}},
            {"secret": {"name": SECRET, "items": [
                {"key": k, "path": k} for k in ("google-client-id", "google-client-secret")]}}
        ]}}
    ]
    return {"apiVersion": "v1", "kind": "Pod", "metadata": {"namespace": NS, "name": NAME},
            "spec": {"restartPolicy": "Never", "activeDeadlineSeconds": 3600,
                     "automountServiceAccountToken": False, "enableServiceLinks": False,
                     "imagePullSecrets": [{"name": "msfukui-ghcr-secret-token"}],
                     "securityContext": {"fsGroup": 33, "seccompProfile": {"type": "RuntimeDefault"}},
                     "initContainers": [init], "containers": [web, tls], "volumes": volumes}}


def pack(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for name, content in entries.items():
            check_name(name)
            if name == "_core/.rehearsal-checks":
                raise ValueError("Reserved rehearsal path")
            system, relative = name.split("/", 1)
            info = tarfile.TarInfo(f"{system}/data/{relative}")
            info.mode = 0o600
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
        checks = []
        for name, content in entries.items():
            system, relative = name.split("/", 1)
            checks.append(f"{hashlib.sha256(content).hexdigest()}  {system}/data/{relative}\n")
        content = "".join(checks).encode()
        info = tarfile.TarInfo("_core/data/.rehearsal-checks")
        info.mode = 0o600
        info.size = len(content)
        tar.addfile(info, io.BytesIO(content))
    return stream.getvalue()


UPLOAD = """
cd /srv/ytsheet2
tar -xf -
sha256sum --check --status _core/data/.rehearsal-checks
mv _core/data/.rehearsal-checks /tmp/checks
sha256sum _core/data/users.cgi > /tmp/accounts
touch /tmp/upload-complete
"""
VERIFY = """
cd /srv/ytsheet2
sha256sum --check --status /tmp/accounts
perl -e '
    open my $users, "<", "_core/data/users.cgi" or die;
    my %known = map { (split /<>/)[0] => 1 } <$users>;
    open my $sessions, "<", "_core/data/login_users.cgi" or die;
    while (<$sessions>) {
        exit 0 if $known{(split /<>/)[0]};
    }
    exit 1;
'
"""


def preflight(image):
    manifest = json.dumps(pod(image)).encode()
    current = remote("get", "deploy", "ytsheet-preview", "-o",
                     "jsonpath={.spec.template.spec.containers[0].image}")
    if current.decode() != image:
        raise ValueError("Only the verified preview image is allowed")
    remote("create", "--dry-run=server", "-f", "-", data=manifest)
    return manifest


def start(image, archive, identity, sha256):
    manifest = preflight(image)
    if archive.stat().st_size > 72 * 1024 * 1024 or hashlib.sha256(archive.read_bytes()).hexdigest() != sha256.lower():
        raise ValueError("Archive does not match the sender's SHA256")
    entries = decrypt(archive, identity)
    if not entries.get("_core/users.cgi"):
        raise ValueError("Missing user inventory for existing-account rehearsal")
    print(json.dumps(summary(entries), indent=2))
    launch(manifest, entries)
    print("Rehearsal ready for up to one hour. Use tunnel, then stop.")


def launch(manifest, entries):
    remote("create", "-f", "-", data=manifest)
    try:
        remote("wait", "--for=jsonpath={.status.phase}=Running", "pod/" + NAME, "--timeout=180s")
        remote("exec", "-i", NAME, "-c", "web", "--", "sh", "-ec",
               UPLOAD, data=pack(entries))
        remote("wait", "--for=condition=Ready", "pod/" + NAME, "--timeout=60s")
    except BaseException:
        stop()
        raise


def stop():
    remote("delete", "pod", NAME, "--ignore-not-found", "--timeout=90s")
    print("Rehearsal stopped")


@contextmanager
def ssh_process(args):
    with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          start_new_session=True) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()


def forwarding_port(stream):
    ready = queue.Queue()

    def read_output():
        for line in stream:
            match = re.fullmatch(rb"Forwarding from 127[.]0[.]0[.]1:([0-9]{1,5}) -> 8443", line.strip())
            if match and 0 < int(match[1]) <= 65535:
                ready.put(int(match[1]))
        ready.put(None)

    threading.Thread(target=read_output, daemon=True).start()
    try:
        port = ready.get(timeout=30)
    except queue.Empty:
        raise RuntimeError("Timed out waiting for kubectl port-forward") from None
    if port is None:
        raise RuntimeError("kubectl port-forward did not start")
    return port


@contextmanager
def tunnel(local_port):
    command = shlex.join(KUBECTL + ["port-forward", "--address=127.0.0.1", "pod/" + NAME, ":8443"])
    # Without a controlling terminal kubectl can outlive a disconnected SSH client.
    ssh = ["ssh", "-o", "ControlPath=none", "-o", "StrictHostKeyChecking=yes"]
    with ssh_process(ssh + ["-tt", HOST, "exec " + command]) as remote_process:
        port = forwarding_port(remote_process.stdout)
        mapping = f"127.0.0.1:{local_port}:127.0.0.1:{port}"
        with ssh_process(ssh + ["-NT", "-o", "ExitOnForwardFailure=yes", "-L", mapping, HOST]) as local:
            yield local, port


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("register", "rotate", "correct-client", "compare-client", "tunnel", "verify", "stop"):
        commands.add_parser(name)
    prepare = commands.add_parser("start")
    prepare.add_argument("--image", required=True)
    prepare.add_argument("--archive", type=Path, required=True)
    prepare.add_argument("--identity", type=Path, required=True)
    prepare.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if args.action == "start":
        start(args.image, args.archive, args.identity, args.sha256)
    elif args.action == "compare-client":
        compare_client()
    elif args.action == "verify":
        remote("exec", NAME, "-c", "web", "--", "sh", "-ec", VERIFY)
        print("Existing session found. User inventory unchanged.")
    elif args.action == "stop":
        stop()
    elif args.action == "tunnel":
        try:
            with tunnel(18443) as (connection, _):
                sys.exit(connection.wait())
        except KeyboardInterrupt:
            sys.exit("Interrupted")
        except RuntimeError as error:
            sys.exit(str(error))
    else:
        register(args.action != "register", correct=args.action == "correct-client")
