import io
from contextlib import redirect_stdout
import unittest
from unittest.mock import MagicMock, patch

import login_check as check


class LoginCheckTest(unittest.TestCase):
    @patch("login_check.CHROME")
    @patch("login_check.sys.stdin.isatty", return_value=True)
    @patch("login_check.r")
    def test_missing_secret_never_starts_pod(self, api, tty, chrome):
        api.remote.return_value = b""
        with self.assertRaisesRegex(RuntimeError, "OAuth keys missing"):
            check.run("image")
        api.launch.assert_not_called()

    @patch("login_check.CHROME")
    @patch("login_check.sys.stdin.isatty", return_value=True)
    @patch("login_check.r")
    @patch("login_check.check_tls", side_effect=RuntimeError("TLS"))
    @patch("login_check.browser_check")
    def test_failed_tls_cleans_up_without_opening_browser(self, browser, tls, api, tty, chrome):
        api.tunnel.return_value.__enter__.return_value = (MagicMock(), 40000)
        api.remote.return_value = b"ready"
        with self.assertRaisesRegex(RuntimeError, "TLS"):
            check.run("image", interactive=True)
        api.launch.assert_called_once_with(api.preflight.return_value, {"_core/users.cgi": b""})
        browser.assert_not_called()
        api.tunnel.return_value.__exit__.assert_called_once()
        self.assertEqual(tls.call_args.args[1], api.tunnel.call_args.args[0])
        api.stop.assert_called_once()

    @patch("login_check.tempfile.TemporaryDirectory")
    @patch("login_check.subprocess.Popen")
    @patch("builtins.input", return_value="")
    @patch("login_check.session", side_effect=["active", "signed-out"])
    def test_checks_login_and_logout(self, session, prompt, process, profile):
        profile.return_value.__enter__.return_value = "isolated"
        browser = process.return_value.__enter__.return_value
        browser.poll.return_value = None
        tunnel = MagicMock()
        tunnel.poll.return_value = None
        with redirect_stdout(io.StringIO()) as output:
            check.browser_check(tunnel, 51234)
        self.assertIn("Google login OK", output.getvalue())
        self.assertIn("Logout OK", output.getvalue())
        self.assertEqual(session.call_count, 2)
        self.assertIn("--user-data-dir=isolated", process.call_args.args[0])
        self.assertIn("--host-resolver-rules=MAP msfukui.page:443 127.0.0.1:51234", process.call_args.args[0])
        browser.terminate.assert_called_once()

    def test_redirect_validation_never_echoes_query(self):
        url = ("https://accounts.google.com/o/oauth2/v2/auth?client_id=example&state=private"
               "&redirect_uri=https%3A%2F%2Fmsfukui.page%2Fytsheet2%2Fdx3rd%2Foauth.cgi")
        check.check_redirect(url, "dx3rd")
        for bad in (url.replace("dx3rd", "myth"), url + "&client_secret=value", url.replace("https:", "http:")):
            with self.assertRaises(RuntimeError) as err:
                check.check_redirect(bad, "dx3rd")
            self.assertNotIn("private", str(err.exception))

    @patch("login_check.r")
    @patch("login_check.browser_check")
    @patch("login_check.subprocess.run")
    def test_default_checks_all_redirects_without_following_or_opening_chrome(self, curl, browser, api):
        api.tunnel.return_value.__enter__.return_value = (MagicMock(), 40000)
        api.remote.return_value = b"ready"
        api.tunnel.return_value.__enter__.return_value[0].poll.return_value = None
        systems = ["dx3rd", "gs", "sw2.0", "sw2.5", "myth"]
        curl.side_effect = [
            MagicMock(returncode=0, stdout=(
                "302 https://accounts.google.com/o/oauth2/v2/auth?client_id=example&state=private"
                f"&redirect_uri={check.URL}{system}/oauth.cgi").encode())
            for system in systems
        ]
        with redirect_stdout(io.StringIO()) as output:
            check.run("image")
        self.assertIn("Google login not tested", output.getvalue())
        self.assertNotIn("private", output.getvalue())
        self.assertEqual(curl.call_count, len(systems))
        for system, call in zip(systems, curl.call_args_list):
            command = call.args[0]
            self.assertEqual(command[:2], ["curl", "-q"])
            self.assertNotIn("-L", command)
            self.assertNotIn("--location", command)
            self.assertEqual(command[-1], check.URL + system + "/oauth.cgi?start=1")
        browser.assert_not_called()
        api.stop.assert_called_once()

    @patch("login_check.r")
    @patch("login_check.check_tls")
    @patch("login_check.phone_check", side_effect=KeyboardInterrupt)
    def test_archive_uses_restored_pod_until_interrupted(self, phone, tls, api):
        api.remote.return_value = b"ready"
        tunnel = MagicMock()
        api.tunnel.return_value.__enter__.return_value = (tunnel, 43210)
        with patch.dict(check.os.environ), self.assertRaises(KeyboardInterrupt):
            check.run("image", phone="phone", archive="copy.age", sha256="a"*64)
        api.start.assert_called_once_with("image", "copy.age", check.Path(check.__file__).resolve().parents[1] / "identity.txt", "a"*64)
        api.launch.assert_not_called()
        phone.assert_called_once_with(tunnel, 43210, "phone", existing=True)
        api.stop.assert_called_once()

    @patch("login_check.r")
    def test_no_phone_no_upload(self, api):
        with self.assertRaises(RuntimeError):
            check.run("image", archive="copy.age", sha256="a"*64)
        api.start.assert_not_called()
        api.launch.assert_not_called()

    @patch("login_check.r.remote", side_effect=RuntimeError("inventory changed"))
    @patch("builtins.input", return_value="")
    def test_inventory_change_stops_before_editing(self, prompt, remote):
        tunnel = MagicMock()
        tunnel.poll.return_value = None
        with self.assertRaisesRegex(RuntimeError, "inventory changed"):
            check.verify_existing(tunnel)
        prompt.assert_called_once()
