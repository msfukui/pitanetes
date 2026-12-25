import base64
import io
import json
import subprocess
import tarfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import rehearsal as r

IMAGE = "ghcr.io/example/cgi@sha256:" + "a" * 64
CLIENT = "test-client.apps.googleusercontent.com"


class RehearsalTest(unittest.TestCase):
    def test_secret_matches_cgi_settings(self):
        secret = json.loads(r.credential_payload(CLIENT, "new-secret"))
        self.assertEqual({"name": "ytsheet-google-oauth", "namespace": "pitanetes-web"}, secret["metadata"])
        self.assertEqual({"google-client-id": CLIENT, "google-client-secret": "new-secret"},
                         {k: base64.b64decode(v).decode() for k, v in secret["data"].items()})

    def test_rotation_checks_client_and_only_replaces_secret(self):
        ops = json.loads(r.credential_payload(CLIENT, "new-secret", "123"))
        self.assertEqual([("test", "/metadata/resourceVersion"), ("test", "/data/google-client-id"),
                          ("replace", "/data/google-client-secret")], [(o["op"], o["path"]) for o in ops])

    def test_bad_credentials_fail_before_write(self):
        for client, secret in (("unknown", "secret"), (CLIENT, ""), (CLIENT, "invalid\nvalue")):
            with self.assertRaises(ValueError):
                r.credential_payload(client, secret)

    @patch("rehearsal.sys.stdin.isatty", return_value=True)
    @patch("rehearsal.getpass.getpass", side_effect=[CLIENT, "test-value"])
    @patch("rehearsal.subprocess.run")
    def test_input_is_not_in_argv_or_errors(self, run, prompt, tty):
        run.side_effect = [subprocess.CompletedProcess([], 0, b"") for _ in range(3)] + [
            subprocess.CompletedProcess([], 1, b"test-value")]
        with self.assertRaises(RuntimeError) as error:
            r.register(False)
        self.assertNotIn("test-value", str(error.exception))
        self.assertEqual(4, run.call_count)
        for call in run.call_args_list[2:]:
            self.assertNotIn(CLIENT, str(call.args))
            self.assertNotIn("test-value", str(call.args))
            self.assertNotIn("apply", str(call.args))
            self.assertEqual(subprocess.DEVNULL, call.kwargs["stderr"])
            self.assertEqual("Secret", json.loads(call.kwargs["input"])["kind"])

    def test_no_public_route_or_persistent_data(self):
        spec = r.pod(IMAGE)["spec"]
        self.assertFalse(spec["automountServiceAccountToken"])
        self.assertNotIn("hostNetwork", spec)
        web, tls = spec["containers"]
        self.assertIn("127.0.0.1:8080", web["command"][2])
        self.assertIn("127.0.0.1:8443", tls["command"][2])
        self.assertNotIn("certificate", [v["name"] for v in web["volumeMounts"]])
        self.assertNotIn("settings", [v["name"] for v in tls["volumeMounts"]])
        for v in spec["volumes"]:
            self.assertNotIn("persistentVolumeClaim", v)
            if "emptyDir" in v:
                self.assertEqual("Memory", v["emptyDir"]["medium"])
        self.assertEqual(set(r.SYSTEMS), {v["subPath"] for v in web["volumeMounts"] if v["name"] == "data"})
        with self.assertRaises(ValueError):
            r.pod("ghcr.io/example/cgi:latest")

    def test_in_memory_upload_layout(self):
        data = r.pack({"_core/users.cgi": b"example", "myth/chara/日本語.zip": b"sheet"})
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            self.assertEqual(["_core/data/users.cgi", "myth/data/chara/日本語.zip", "_core/data/.rehearsal-checks"], tar.getnames())
            self.assertTrue(all(f.isfile() and f.mode == 0o600 for f in tar))

    @patch("rehearsal.remote", return_value=IMAGE.encode())
    def test_wrong_checksum_never_creates_pod(self, remote):
        with self.assertRaises(ValueError):
            r.start(IMAGE, Path(__file__), None, "0" * 64)
        self.assertIn("--dry-run=server", remote.call_args.args)

    @patch("rehearsal.sys.stdin.isatty", return_value=True)
    @patch("rehearsal.getpass.getpass", return_value=CLIENT)
    @patch("rehearsal.remote")
    @patch("builtins.print")
    def test_comparison_only_reports_match(self, output, remote, prompt, tty):
        for value, expected in ((CLIENT, "MATCH"), ("other", "MISMATCH")):
            remote.return_value = base64.b64encode(value.encode())
            r.compare_client()
            output.assert_called_with(expected)
            remote.assert_called_with("get", "secret", r.SECRET, "-o", "jsonpath={.data.google-client-id}")

    def test_id_correction_can_keep_secret(self):
        ops = json.loads(r.credential_payload(CLIENT, "", "42", correct=True))
        self.assertEqual([("test", "/metadata/resourceVersion"), ("replace", "/data/google-client-id")],
                         [(op["op"], op["path"]) for op in ops])
        with self.assertRaises(ValueError):
            r.credential_payload(CLIENT, "", "42")
        with self.assertRaises(ValueError):
            r.credential_payload(CLIENT, "new-secret", correct=True)

    @patch("rehearsal.sys.stdin.isatty", return_value=True)
    @patch("rehearsal.getpass.getpass", side_effect=[CLIENT, "replacement"])
    @patch("rehearsal.remote", side_effect=[b"", b"42", b"", b"", base64.b64encode(CLIENT.encode())])
    @patch("builtins.print")
    def test_client_and_secret_change_in_one_patch(self, output, remote, prompt, tty):
        r.register(True, correct=True)
        dry, write = remote.call_args_list[2:4]
        self.assertIn("--dry-run=server", dry.args)
        self.assertEqual(dry.kwargs, write.kwargs)
        self.assertEqual(write.args[0], "patch")
        ops = json.loads(write.kwargs["data"])
        self.assertEqual(["test", "replace", "replace"], [op["op"] for op in ops])
        self.assertEqual(base64.b64decode(ops[2]["value"]), b"replacement")
        self.assertNotIn("replacement", str(write.args))
        output.assert_any_call("Client ID MATCH")


class TunnelTest(unittest.TestCase):
    @patch("rehearsal.subprocess.Popen")
    def test_interrupt_stops_both_connections(self, popen):
        remote, local = MagicMock(), MagicMock()
        for process in (remote, local):
            process.__enter__.return_value = process
            process.poll.return_value = None
        remote.stdout = io.BytesIO(b"banner\r\nForwarding from 127.0.0.1:49152 -> 8443\r\n")
        popen.side_effect = [remote, local]
        with self.assertRaises(KeyboardInterrupt):
            with r.tunnel(50000):
                raise KeyboardInterrupt
        command = popen.call_args_list[0].args[0]
        self.assertIn("-tt", command)
        self.assertTrue(command[-1].endswith("pod/ytsheet-rehearsal :8443"))
        self.assertIn("127.0.0.1:50000:127.0.0.1:49152", popen.call_args.args[0])
        for process in (remote, local):
            process.terminate.assert_called_once()

    def test_rejects_unexpected_forwarding_destination(self):
        for line in (b"", b"0.0.0.0:443 -> 8443", b"127.0.0.1:65536 -> 8443", b"127.0.0.1:8000 -> 80"):
            with self.assertRaises(RuntimeError):
                r.forwarding_port(io.BytesIO(b"Forwarding from " + line))
