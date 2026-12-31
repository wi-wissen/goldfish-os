#!/usr/bin/env python3
"""TEST ONLY: announces a printer in one mDNS packet, in ways that a filter
could miss, or a device of the classroom management.

    mdns-printer.py plain|case|query|fragments|classroom

plain      _ipp._tcp as usual; the service instance is called like the kind
case       _IpP._tcp: DNS names have no case
query      the records in a packet that calls itself a query
fragments  behind so much else that IP takes the packet apart
classroom  _goldfish-classroom._tcp, which must be found
"""

import socket
import struct
import sys

IP_MTU_DISCOVER, IP_PMTUDISC_DONT = 10, 0


def name(*labels):
    return b"".join(bytes([len(label)]) + label for label in labels) + b"\0"


def record(owner, kind, data, flush=True):
    return owner + struct.pack("!HHIH", kind, 0x8001 if flush else 1, 120, len(data)) + data


def main():
    kind = sys.argv[1]
    service = {"case": b"_IpP", "classroom": b"_goldfish-classroom"}.get(kind, b"_ipp")
    service_type = name(service, b"_tcp", b"local")
    instance = bytes([len(kind)]) + kind.encode() + service_type
    host = name(b"laptop", b"local")
    records = [record(service_type, 12, instance, flush=False),
               record(instance, 33, struct.pack("!HHH", 0, 0, 631) + host),
               record(instance, 16, b"\x0crp=ipp/print"),
               record(host, 1, socket.inet_aton(socket.gethostbyname(socket.gethostname())))]
    if kind == "fragments":
        records = [record(name(b"fill%d" % i, b"local"), 16, b"\xff" + b"x" * 255) for i in range(11)] + records
    packet = struct.pack("!6H", 0, 0 if kind == "query" else 0x8400, 0, len(records), 0, 0) + b"".join(records)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
        out.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        out.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        out.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        out.setsockopt(socket.IPPROTO_IP, IP_MTU_DISCOVER, IP_PMTUDISC_DONT)
        out.bind(("", 5353))
        out.sendto(packet, ("224.0.0.251", 5353))


if __name__ == "__main__":
    main()
