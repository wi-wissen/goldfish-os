#!/usr/bin/env python3
"""What LocalSend tells other devices about this one (check 26 of run-test.sh).

    localsend-probe.py announcement SECONDS
        Run as root before LocalSend starts. LocalSend announces itself to
        other devices with a UDP datagram to the multicast group
        224.0.0.167, port 53317, holding JSON with its alias. The datagram
        is read from a packet socket, which sees what leaves the network
        interfaces without binding the port LocalSend itself uses. Prints
        the JSON of the first announcement, or exits 1 if none was seen.

    localsend-probe.py info CERT KEY
        Prints the answer of LocalSend's HTTP API to GET
        /api/localsend/v2/info on port 53317 (what other devices ask when
        they find this one), over HTTPS (LocalSend's default, with its own
        self-signed certificate) or else plain HTTP. Over HTTPS LocalSend
        only talks to clients that present a certificate, as other LocalSend
        devices do; any valid self-signed one (CERT, KEY in PEM) will do.
        Exits 1 if neither answers.
"""

import json
import ssl
import socket
import struct
import sys
import time
import urllib.request

GROUP = socket.inet_aton("224.0.0.167")
PORT = 53317
ETH_P_IP = 0x0800


def announcement(packet):
    """The JSON of a LocalSend announcement in an IPv4 packet, or None."""
    if len(packet) < 20 or packet[0] >> 4 != 4 or packet[9] != socket.IPPROTO_UDP:
        return None
    if packet[16:20] != GROUP:
        return None
    header = (packet[0] & 0x0F) * 4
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
    # SOCK_DGRAM: the link layer header is removed, each packet starts with
    # its IP header.
    sock = socket.socket(socket.AF_PACKET, socket.SOCK_DGRAM, socket.htons(ETH_P_IP))
    while (left := deadline - time.monotonic()) > 0:
        sock.settimeout(left)
        try:
            message = announcement(sock.recv(65535))
        except socket.timeout:
            break
        if message is not None:
            print(json.dumps(message), flush=True)
            return 0
    print("no LocalSend announcement seen", file=sys.stderr)
    return 1


def info(cert, key):
    # LocalSend's certificate is self-signed and not checked by other
    # devices either (they compare its fingerprint).
    context = ssl._create_unverified_context()
    context.load_cert_chain(cert, key)
    for scheme in ("https", "http"):
        url = f"{scheme}://127.0.0.1:{PORT}/api/localsend/v2/info"
        try:
            with urllib.request.urlopen(url, context=context, timeout=5) as answer:
                print(answer.read().decode())
                return 0
        except OSError as error:
            print(f"{url}: {error}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    if sys.argv[1:2] == ["announcement"]:
        sys.exit(wait_for_announcement(float(sys.argv[2])))
    if sys.argv[1:2] == ["info"] and len(sys.argv) == 4:
        sys.exit(info(sys.argv[2], sys.argv[3]))
    sys.exit(__doc__)
