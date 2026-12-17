#!/usr/bin/python3
"""TEST ONLY (stage2-checks.sh): network helpers for the checks of the
internet block and Wake-on-LAN in the container.

    stage2-net.py reach HOST PORT
        prints "ok" if a TCP connection opens within 3 s, else the error
    stage2-net.py hold HOST PORT FILE
        opens a connection, writes "open" to FILE, waits until FILE says
        "try", then sends a request and writes what happened ("alive" if
        the answer came, else the error)
    stage2-net.py wol-listen PORT SECONDS
        prints every UDP packet to PORT as {"from", "bytes" (hex)}, one JSON
        line each, for SECONDS
    stage2-net.py serve PORT
        a tiny HTTP server on all addresses of PORT (IPv4, and IPv6 if the
        kernel has it)
"""

import json
import os
import socket
import sys
import time


def reach(host, port):
    try:
        with socket.create_connection((host, int(port)), timeout=3):
            print("ok", flush=True)
    except OSError as error:
        print(type(error).__name__, error, flush=True)


def hold(host, port, path):
    sock = socket.create_connection((host, int(port)), timeout=3)
    with open(path, "w") as f:
        f.write("open")
    while open(path).read().strip() != "try":
        time.sleep(0.2)
    try:
        sock.settimeout(3)
        sock.sendall(b"GET / HTTP/1.0\r\n\r\n")
        data = sock.recv(100)
        result = "alive" if data else "closed"
    except OSError as error:
        result = f"{type(error).__name__} {error}"
    with open(path, "w") as f:
        f.write(result)


def wol_listen(port, seconds):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.bind(("0.0.0.0", int(port)))
    end = time.time() + float(seconds)
    while time.time() < end:
        sock.settimeout(max(0.1, end - time.time()))
        try:
            data, sender = sock.recvfrom(2048)
        except socket.timeout:
            break
        print(json.dumps({"from": sender[0], "bytes": data.hex()}), flush=True)


def serve(port):
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"hello\n")

        def log_message(self, *_args):
            pass

    class Server(HTTPServer):
        address_family = socket.AF_INET6

        def server_bind(self):
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
            super().server_bind()

    if os.path.isdir("/proc/sys/net/ipv6"):
        Server(("::", int(port)), Handler).serve_forever()
    HTTPServer(("0.0.0.0", int(port)), Handler).serve_forever()


if __name__ == "__main__":
    command, args = sys.argv[1], sys.argv[2:]
    {"reach": reach, "hold": hold, "wol-listen": wol_listen, "serve": serve}[command](*args)
    os._exit(0)
