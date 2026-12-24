import argparse
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from zipfile import ZipFile

SYSTEMS = ("_core", "dx3rd", "gs", "sw2.0", "sw2.5", "myth")
LIMIT = 64 * 1024 * 1024


def walk_error(error):
    raise error


def paths(base):
    for parent, dirs, files in os.walk(base, onerror=walk_error):
        for name in sorted(dirs + files):
            yield Path(parent) / name


def linked(path):
    info = path.lstat()
    return path.is_symlink() or bool(getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def excluded(name):
    parts = name.casefold().split("/")
    return (name.casefold() in ("_core/login_users.cgi", "_core/token.cgi")
            or parts[-1].endswith((".lock", ":zone.identifier")) or ".tmp" in parts)


def inventory(root, layout):
    if not root.is_dir() or linked(root):
        raise ValueError("Source root must be a regular directory")
    entries = {}
    total = 0
    for system in SYSTEMS:
        base = root / system
        if not base.is_dir() or linked(base):
            raise ValueError("Linked system directory")
        if layout == "legacy":
            base = base / "data"
        if not base.is_dir() or linked(base):
            raise ValueError(f"Missing or linked directory for {system}")
        for path in paths(base):
            if linked(path) or not (path.is_file() or path.is_dir()):
                raise ValueError("Only regular files and directories are supported")
            if path.is_dir():
                continue
            name = system + "/" + path.relative_to(base).as_posix()
            if excluded(name):
                continue
            check_name(name)
            total += path.stat().st_size
            if total > LIMIT:
                raise ValueError("Snapshot exceeds 64 MiB")
            entries[name] = path.read_bytes()
    return entries


def check_name(name):
    parts = name.split("/")
    if (len(parts) < 2 or parts[0] not in SYSTEMS or "\\" in name or ":" in name
            or any(not p or p.endswith((" ", ".")) or any(ord(c) < 32 for c in p) for p in parts)):
        raise ValueError("Invalid snapshot path")


def summary(entries):
    stats = {system: {"files": 0, "bytes": 0} for system in SYSTEMS}
    for name, data in entries.items():
        group = stats[name.split("/", 1)[0]]
        group["files"] += 1
        group["bytes"] += len(data)
    return stats


def backup(root, layout, archive, recipient):
    if not recipient.startswith("age1"):
        raise ValueError("Expected an age public key")
    if archive.resolve().is_relative_to(root.resolve()):
        raise ValueError("Write the snapshot outside the source directory")
    entries = inventory(root, layout)
    if not entries:
        raise ValueError("Empty snapshot")
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as z:
        z.writestr("manifest.json", json.dumps(summary(entries)))
        for name, data in entries.items():
            z.writestr(name, data)
    encrypted = subprocess.run(["age", "-r", recipient], input=buffer.getvalue(),
                               stdout=subprocess.PIPE, check=True).stdout
    with archive.open("xb") as out:
        out.write(encrypted)
    return summary(entries)


def decrypt(archive, identity):
    if archive.stat().st_size > LIMIT + 8 * 1024 * 1024:
        raise ValueError("Encrypted file is too large")
    data = subprocess.run(["age", "-d", "-i", str(identity), str(archive.resolve())],
                          stdout=subprocess.PIPE, check=True).stdout
    with ZipFile(io.BytesIO(data)) as z:
        files = z.infolist()
        if len(files) != len(set(z.namelist())) or sum(f.file_size for f in files) > LIMIT + 4096:
            raise ValueError("Duplicate entries or oversized snapshot")
        manifest = json.loads(z.read("manifest.json"))
        entries = {}
        for f in files:
            if f.filename == "manifest.json":
                continue
            check_name(f.filename)
            if excluded(f.filename):
                raise ValueError("Unexpected session or temporary file")
            entries[f.filename] = z.read(f)
        if not entries or summary(entries) != manifest:
            raise ValueError("Invalid snapshot inventory")
        return entries


def restore(archive, identity, destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Restore requires a new directory")
    entries = decrypt(archive, identity)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp) / "data"
        for system in SYSTEMS:
            (stage / system).mkdir(parents=True)
        for name, content in entries.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                out.write(content)
        if inventory(stage, "pv") != entries:
            raise ValueError("Restored content differs")
        stage.rename(destination)
    return summary(entries)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="operation", required=True)
    save = commands.add_parser("backup")
    save.add_argument("root", type=Path)
    save.add_argument("archive", type=Path)
    save.add_argument("--recipient", required=True)
    save.add_argument("--layout", required=True, choices=["legacy", "pv"])
    load = commands.add_parser("restore")
    load.add_argument("archive", type=Path)
    load.add_argument("destination", type=Path)
    load.add_argument("--identity", type=Path, required=True)
    args = vars(parser.parse_args())
    action = args.pop("operation")
    print(json.dumps((backup if action == "backup" else restore)(**args), indent=2))
