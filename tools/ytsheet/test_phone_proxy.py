import socket
import threading
import unittest

from phone_proxy import Proxy, phone_address


class PhoneProxyTest(unittest.TestCase):
    def setUp(self):
        self.proxy = Proxy("127.0.0.1", "127.0.0.2", 1)
        self.addCleanup(self.proxy.server_close)
        self.proxy.phone = "127.0.0.1"
        thread = threading.Thread(target=self.proxy.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.proxy.shutdown)

    def request(self, line):
        with socket.create_connection(self.proxy.server_address, timeout=3) as client:
            client.sendall(line.encode() + b" HTTP/1.1\r\n\r\n")
            return client.makefile("rb").read()

    def test_only_selected_phone(self):
        self.assertFalse(self.proxy.verify_request(None, ("127.0.0.2", 5000)))
        for ip in ("192.168.11.1", "192.168.10.191", "192.168.10.255", "::1", "0.0.0.0"):
            with self.assertRaises(ValueError):
                phone_address(ip, "192.168.10.191")

    def test_pac_only_routes_site(self):
        data = self.request("GET " + self.proxy.path)
        self.assertIn(b'application/x-ns-proxy-autoconfig', data)
        self.assertIn(b'if (host === "msfukui.page") return "PROXY ', data)
        self.assertIn(b'return "DIRECT"', data)
        for line in ("GET /other.pac", "CONNECT accounts.google.com:443", "CONNECT msfukui.page:80"):
            self.assertIn(b"403 Forbidden", self.request(line))

    def test_site_tunnel_relays_bytes(self):
        with socket.socket() as upstream:
            upstream.bind(("127.0.0.1", 0))
            upstream.listen()
            upstream.settimeout(3)
            self.proxy.port = upstream.getsockname()[1]
            with socket.create_connection(self.proxy.server_address, timeout=3) as client:
                client.sendall(b"CONNECT msfukui.page:443 HTTP/1.1\r\n\r\n")
                self.assertIn(b"200 Connection Established", client.recv(1024))
                with upstream.accept()[0] as server:
                    server.settimeout(3)
                    client.sendall(b"test")
                    self.assertEqual(server.recv(4), b"test")
                    server.sendall(b"reply")
                    self.assertEqual(client.recv(5), b"reply")
