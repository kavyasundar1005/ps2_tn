
"""Restricted outbound proxy for the isolated website inspector."""

import http.server
import ipaddress
import select
import socket
import socketserver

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


def is_blocked_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped

    return (
        not ip.is_global
        or any(ip in network for network in BLOCKED_NETS)
    )


def resolve_and_validate(host: str) -> str:
    # Reject malformed hostnames and IP literals that are not public.
    if not host or any(c in host for c in "/\\@?#"):
        raise ValueError("Invalid hostname")

    infos = socket.getaddrinfo(
        host, None, type=socket.SOCK_STREAM
    )

    if not infos:
        raise ValueError("DNS returned no addresses")

    addresses = {info[4][0] for info in infos}

    # Reject the entire hostname if ANY result is non-public.
    for address in addresses:
        if is_blocked_ip(address):
            raise ValueError("Hostname resolves to a blocked address")

    return next(iter(addresses))


class ValidatingProxyHandler(http.server.BaseHTTPRequestHandler):

    def do_CONNECT(self):
        try:
            host, separator, port_text = self.path.rpartition(":")
            if not separator:
                raise ValueError("Invalid CONNECT destination")

            host = host.strip("[]")
            port = int(port_text)

            if port not in (80, 443):
                raise ValueError("Only ports 80 and 443 are allowed")

            validated_ip = resolve_and_validate(host)

            upstream = socket.create_connection(
                (validated_ip, port), timeout=10
            )
            upstream.settimeout(None)

        except Exception:
            self.send_error(403, "Destination blocked or invalid")
            return

        self.send_response(200, "Connection Established")
        self.end_headers()

        self._tunnel(self.connection, upstream)

    def do_GET(self):
        self.send_error(403, "Only HTTPS CONNECT is supported")

    def do_POST(self):
        self.send_error(403, "Only HTTPS CONNECT is supported")

    def _tunnel(self, client, upstream):
        sockets = [client, upstream]

        try:
            while True:
                readable, _, _ = select.select(
                    sockets, [], [], 15
                )

                if not readable:
                    break

                for current in readable:
                    data = current.recv(8192)

                    if not data:
                        return

                    destination = (
                        upstream if current is client else client
                    )
                    destination.sendall(data)

        except (OSError, ValueError):
            pass

        finally:
            upstream.close()

    def log_message(self, format, *args):
        pass


class ThreadedProxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 20


if __name__ == "__main__":
    with ThreadedProxy(
        ("0.0.0.0", 8888),
        ValidatingProxyHandler
    ) as server:
        server.serve_forever()
