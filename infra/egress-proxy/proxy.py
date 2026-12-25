"""Validating Egress Proxy for isolated Playwright container (prevents SSRF & DNS rebinding)."""
import http.server
import ipaddress
import socket
import socketserver
from urllib.parse import urlparse

BLOCKED_NETS = [
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fc00::/7"),
]


def is_blocked_ip(ip_str: str) -> bool:
    ip_obj = ipaddress.ip_address(ip_str)
    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
        return True
    return any(ip_obj in net for net in BLOCKED_NETS)


def resolve_and_validate(host: str) -> str:
    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    if not infos:
        raise ValueError("DNS resolution returned no records")
    for info in infos:
        ip_str = info[4][0]
        if is_blocked_ip(ip_str):
            raise ValueError(f"Blocked internal/private IP {ip_str}")
    return infos[0][4][0]


class ValidatingProxyHandler(http.server.BaseHTTPRequestHandler):
    def do_CONNECT(self):
        host, _, port_str = self.path.partition(":")
        port = int(port_str or 443)
        if port not in (80, 443):
            self.send_error(403, "Only ports 80 and 443 allowed")
            return
        try:
            validated_ip = resolve_and_validate(host)
            upstream = socket.create_connection((validated_ip, port), timeout=10)
        except Exception as exc:
            self.send_error(403, f"SSRF/DNS blocked: {exc}")
            return
        self.send_response(200, "Connection Established")
        self.end_headers()
        self._tunnel(self.connection, upstream)

    def _tunnel(self, client_sock, upstream_sock):
        import select
        socks = [client_sock, upstream_sock]
        try:
            while True:
                r, _, _ = select.select(socks, [], [], 15)
                if not r:
                    break
                for s in r:
                    data = s.recv(8192)
                    if not data:
                        return
                    (upstream_sock if s is client_sock else client_sock).sendall(data)
        finally:
            upstream_sock.close()


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("0.0.0.0", 8888), ValidatingProxyHandler) as httpd:
        httpd.serve_forever()
