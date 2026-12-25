import ipaddress
import secrets
import select
import socket
import socketserver
import sys


def phone_address(value, host):
    subnet = ipaddress.IPv4Network(host + "/24", strict=False)
    address = ipaddress.IPv4Address(value)
    if address not in subnet or address in (subnet.network_address, subnet.broadcast_address, ipaddress.IPv4Address(host)):
        raise ValueError("Expected a phone on the same /24 as framy")
    return str(address)


def pac(address):
    return (f'function FindProxyForURL(url, host) {{\n'
            f'  if (host === "msfukui.page") return "PROXY {address}";\n'
            '  return "DIRECT";\n}\n').encode()


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        client = self.request
        client.settimeout(10)
        try:
            header = bytearray()
            while not header.endswith(b"\r\n\r\n"):
                data = client.recv(2048)
                if not data or len(header) + len(data) > 8192:
                    return
                header.extend(data)
            line = header.split(b"\r\n", 1)[0].split()
            if len(line) != 3 or line[2] not in (b"HTTP/1.0", b"HTTP/1.1"):
                return
            if line[:2] == [b"GET", self.server.path.encode()]:
                body = pac(self.server.endpoint)
                client.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ns-proxy-autoconfig\r\n"
                               b"Cache-Control: no-store\r\nConnection: close\r\nContent-Length: "
                               + str(len(body)).encode() + b"\r\n\r\n" + body)
                return
            if line[:2] != [b"CONNECT", b"msfukui.page:443"]:
                client.sendall(b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n")
                return
            with socket.create_connection(("127.0.0.1", self.server.port), timeout=10) as upstream:
                client.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                while True:
                    readable = select.select([client, upstream], [], [], 60)[0]
                    if not readable:
                        return
                    for src in readable:
                        chunk = src.recv(32768)
                        if not chunk:
                            return
                        if src is client and not self.server.connected:
                            self.server.connected = True
                            print("CONNECTED", flush=True)
                        (upstream if src is client else client).sendall(chunk)
        except OSError:
            return


class Proxy(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, host, phone, port):
        self.phone = phone_address(phone, host)
        self.port = port
        self.connected = False
        self.path = "/" + secrets.token_hex(6) + ".pac"
        super().__init__((host, 0), Handler)
        self.endpoint = "%s:%d" % self.server_address

    def verify_request(self, request, client_address):
        return client_address[0] == self.phone


if __name__ == "__main__":
    host, phone, port = sys.argv[1:]
    with Proxy(host, phone, int(port)) as server:
        print("http://" + server.endpoint + server.path, flush=True)
        server.serve_forever()
