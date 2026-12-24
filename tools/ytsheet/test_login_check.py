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
        api.remote.return_value = b"ready"
        with self.assertRaisesRegex(RuntimeError, "TLS"):
            check.run("image")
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
        check.check_redirect(url)
        for bad in (url.replace("dx3rd", "myth"), url + "&client_secret=value", url.replace("https:", "http:")):
            with self.assertRaises(RuntimeError) as err:
                check.check_redirect(bad)
            self.assertNotIn("private", str(err.exception))
