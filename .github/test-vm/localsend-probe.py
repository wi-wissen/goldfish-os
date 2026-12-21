#!/usr/bin/env python3
"""What LocalSend tells other devices about this one (check 26 of run-test.sh).

    localsend-probe.py announcement SECONDS
        Run as root before LocalSend starts. LocalSend announces itself to
        other devices with a UDP datagram to the multicast group
        224.0.0.167 (and an IPv6 group), port 53317, holding JSON with its
        alias. The datagram
        is read from a packet socket, which sees what leaves the network
        interfaces without binding the port LocalSend itself uses. Prints
        the JSON of the first announcement, or exits 1 if none was seen.

    localsend-probe.py info CERT KEY [HOST]
        Prints the answer of LocalSend's HTTP API to GET
        /api/localsend/v2/info on port 53317 (what other devices ask when
        they find this one), over HTTPS (LocalSend's default, with its own
        self-signed certificate) or else plain HTTP. Over HTTPS LocalSend
        only talks to clients that present a certificate, as other LocalSend
        devices do; any valid self-signed one (CERT, KEY in PEM) will do.
        Exits 1 if neither answers. HOST (default 127.0.0.1): another
        device's LocalSend.

    localsend-probe.py peer SECONDS [announce]
        Acts as another LocalSend device for SECONDS (the classroom block
        "Netzlaufwerke und LocalSend", classroom-localsend-checks.sh): an
        HTTP server on TCP port 53317 that answers LocalSend's
        POST /api/localsend/v2/register, and a UDP socket on port 53317 in
        LocalSend's multicast group. With "announce", it announces itself
        to the group every two seconds, as LocalSend does when it starts
        (https://github.com/localsend/protocol: other devices answer with
        a register request over HTTP, or a UDP message). Prints one JSON
        line per request or datagram from another address:
        {"from", "kind" ("tcp" for any connection, "http", "udp"), ...}.

    localsend-probe.py poke HOST
        What a LocalSend on this device sends out: a TCP connection to
        HOST port 53317 and an announcement to the multicast group. Prints
        "tcp ok" or the error; exits 0 either way.
"""

import http.server
import json
import ssl
import socket
import socketserver
import struct
import sys
import threading
import time
import urllib.request

GROUP = socket.inet_aton("224.0.0.167")
PORT = 53317
ETH_P_ALL = 0x0003
ETH_P_IP = 0x0800
ETH_P_IPV6 = 0x86DD


def announcement(packet, protocol):
    """The JSON of a LocalSend announcement in an IP packet, or None: a UDP
    datagram to port 53317 of a multicast group (IPv4 224.0.0.167; IPv6, in
    LocalSend 1.19 ff12::fd3a:e420) holding JSON with an alias."""
    if protocol == ETH_P_IP and len(packet) >= 20 and packet[0] >> 4 == 4:
        if packet[9] != socket.IPPROTO_UDP or packet[16:20] != GROUP:
            return None
        header = (packet[0] & 0x0F) * 4
    elif protocol == ETH_P_IPV6 and len(packet) >= 40 and packet[0] >> 4 == 6:
        # Next header UDP (LocalSend's datagrams carry no extension
        # headers), destination a multicast address (ff00::/8).
        if packet[6] != socket.IPPROTO_UDP or packet[24] != 0xFF:
            return None
        header = 40
    else:
        return None
    if len(packet) < header + 8:
        return None
    _, dst_port, length, _ = struct.unpack("!HHHH", packet[header:header + 8])
    if dst_port != PORT:
        return None
    try:
        message = json.loads(packet[header + 8:header + length])
    except ValueError:
        return None
    return message if isinstance(message, dict) and "alias" in message else None


def wait_for_announcement(seconds):
    deadline = time.monotonic() + seconds
    # ETH_P_ALL: a packet socket for a single protocol (ETH_P_IP) only gets
    # incoming packets, not the ones this device sends. SOCK_DGRAM: the link
    # layer header is removed, each packet starts with its IP header.
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(ETH_P_ALL))
    while (left := deadline - time.monotonic()) > 0:
        sock.settimeout(left)
        try:
            packet, (_, protocol, *_) = sock.recvfrom(65535)
        except socket.timeout:
            break
        message = announcement(packet, protocol)
        if message is not None:
            print(json.dumps(message), flush=True)
            return 0
    print("no LocalSend announcement seen", file=sys.stderr)
    return 1


def info(cert, key, host="127.0.0.1"):
    # LocalSend's certificate is self-signed and not checked by other
    # devices either (they compare its fingerprint).
    context = ssl._create_unverified_context()
    context.load_cert_chain(cert, key)
    for scheme in ("https", "http"):
        url = f"{scheme}://{host}:{PORT}/api/localsend/v2/info"
        try:
            with urllib.request.urlopen(url, context=context, timeout=5) as answer:
                print(answer.read().decode())
                return 0
        except OSError as error:
            print(f"{url}: {error}", file=sys.stderr)
    return 1


PROBE_INFO = {"alias": "goldfish-test-probe", "version": "2.1", "deviceModel": None, "deviceType": "desktop",
              "fingerprint": "goldfish-test-probe", "port": PORT, "protocol": "http", "download": False}
OUTPUT_LOCK = threading.Lock()


def own_addresses():
    found = {"127.0.0.1"}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))   # no packet is sent; it picks the outgoing address
            found.add(sock.getsockname()[0])
    except OSError:
        pass
    return found


def report(event):
    with OUTPUT_LOCK:
        print(json.dumps(event), flush=True)


def announce_once(sock, announce=True):
    message = dict(PROBE_INFO, announce=announce, announcement=announce)
    sock.sendto(json.dumps(message).encode(), ("224.0.0.167", PORT))


def multicast_socket():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
    return sock


def peer(seconds, do_announce):
    mine = own_addresses()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            try:
                alias = json.loads(body).get("alias")
            except (ValueError, AttributeError):
                alias = None
            if self.client_address[0] not in mine:
                report({"from": self.client_address[0], "kind": "http", "path": self.path, "alias": alias})
            answer = json.dumps(PROBE_INFO).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        do_GET = do_POST

        def setup(self):
            super().setup()
            if self.client_address[0] not in mine:
                report({"from": self.client_address[0], "kind": "tcp"})

        def log_message(self, *_args):
            pass

    class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
        allow_reuse_address = True
        daemon_threads = True

    server = Server(("0.0.0.0", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    sock = multicast_socket()
    sock.bind(("0.0.0.0", PORT))
    membership = struct.pack("4s4s", GROUP, socket.inet_aton("0.0.0.0"))
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
    deadline = time.monotonic() + seconds
    next_announce = time.monotonic()
    while (left := deadline - time.monotonic()) > 0:
        if do_announce and time.monotonic() >= next_announce:
            announce_once(sock)
            next_announce = time.monotonic() + 2
        sock.settimeout(min(left, 0.5))
        try:
            data, (address, _port) = sock.recvfrom(65535)
        except socket.timeout:
            continue
        if address in mine:
            continue
        try:
            message = json.loads(data)
        except ValueError:
            message = {}
        alias = message.get("alias") if isinstance(message, dict) else None
        report({"from": address, "kind": "udp", "alias": alias,
                "announce": message.get("announce") if isinstance(message, dict) else None})
    server.shutdown()
    return 0


def poke(host):
    try:
        with socket.create_connection((host, PORT), timeout=5):
            print("tcp ok", flush=True)
    except OSError as error:
        print(f"tcp {type(error).__name__} {error}", flush=True)
    try:
        sock = multicast_socket()
        announce_once(sock)
        print("udp sent", flush=True)
    except OSError as error:
        print(f"udp {type(error).__name__} {error}", flush=True)
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["announcement"]:
        sys.exit(wait_for_announcement(float(sys.argv[2])))
    if sys.argv[1:2] == ["info"] and len(sys.argv) in (4, 5):
        sys.exit(info(*sys.argv[2:]))
    if sys.argv[1:2] == ["peer"] and len(sys.argv) in (3, 4):
        sys.exit(peer(float(sys.argv[2]), sys.argv[3:] == ["announce"]))
    if sys.argv[1:2] == ["poke"] and len(sys.argv) == 3:
        sys.exit(poke(sys.argv[2]))
    sys.exit(__doc__)
