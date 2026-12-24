import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from transfer import SYSTEMS, backup, check_name, decrypt, inventory, restore


class TransferTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "legacy"
        self.archive = self.root / "snapshot.age"
        self.key = self.root / "identity"
        self.target = self.root / "pv"
        subprocess.run(["age-keygen", "-o", str(self.key)], check=True, stderr=subprocess.PIPE)
        self.recipient = subprocess.check_output(["age-keygen", "-y", str(self.key)], text=True).strip()
        for system in SYSTEMS:
            (self.source / system / "data").mkdir(parents=True)
        (self.source / "_core/data/users.cgi").write_bytes(b"test user")
        (self.source / "_core/data/login_users.cgi").write_bytes(b"old session")
        (self.source / "_core/data/token.cgi").write_bytes(b"old token")
        (self.source / "myth/config.cgi").write_bytes(b"excluded")
        sheet = self.source / "myth/data/chara/テスト.zip"
        sheet.parent.mkdir()
        sheet.write_bytes(b"test sheet")

    def test_round_trip_and_second_backup(self):
        stats = backup(self.source, "legacy", self.archive, self.recipient)
        self.assertNotIn(b"test user", self.archive.read_bytes())
        self.assertEqual(stats, restore(self.archive, self.key, self.target))
        self.assertEqual(set(SYSTEMS), {p.name for p in self.target.iterdir()})
        self.assertEqual({"_core/users.cgi": b"test user", "myth/chara/テスト.zip": b"test sheet"},
                         inventory(self.target, "pv"))
        self.assertFalse((self.target / "_core/login_users.cgi").exists())
        self.assertFalse((self.target / "_core/token.cgi").exists())
        self.assertEqual(stats, backup(self.target, "pv", self.root / "second.age", self.recipient))
        with self.assertRaises(ValueError):
            restore(self.archive, self.key, self.target)
        with self.assertRaises(FileExistsError):
            backup(self.source, "legacy", self.archive, self.recipient)

    def test_incomplete_snapshot_leaves_no_destination(self):
        backup(self.source, "legacy", self.archive, self.recipient)
        self.archive.write_bytes(self.archive.read_bytes()[:-5])
        with self.assertRaises(subprocess.CalledProcessError):
            restore(self.archive, self.key, self.target)
        self.assertFalse(self.target.exists())

    def test_incomplete_source_or_link_fails(self):
        link = self.source / "gs/data/link"
        link.symlink_to(self.key)
        with self.assertRaises(ValueError):
            inventory(self.source, "legacy")
        link.unlink()
        link.parent.rmdir()
        with self.assertRaises(ValueError):
            inventory(self.source, "legacy")

    def test_only_relative_data_paths(self):
        for path in ("../file", "myth/../file", "/tmp/file", "gs/C:file", "gs/..\\file"):
            with self.assertRaises(ValueError):
                check_name(path)

    @unittest.skipUnless(os.name == "nt", "Windows junction")
    def test_junction_is_not_followed(self):
        link = self.source / "gs/data/junction"
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(link), str(self.source / "myth")], check=True)
        with self.assertRaises(ValueError):
            inventory(self.source, "legacy")

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell")
    def test_windows_export(self):
        subprocess.run(["pwsh", "-NoProfile", "-File", "backup-windows.ps1",
                        "-Root", str(self.source), "-Recipient", self.recipient,
                        "-Archive", str(self.archive)], check=True)
        self.assertEqual(inventory(self.source, "legacy"), decrypt(self.archive, self.key))

    def test_session_exclusion_is_case_insensitive(self):
        (self.source / "_core/data/TOKEN.CGI.lock").write_bytes(b"lock")
        (self.source / "_core/data/Login_Users.CGI").write_bytes(b"session")
        self.assertEqual(len(inventory(self.source, "legacy")), 2)
