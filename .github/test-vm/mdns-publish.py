#!/usr/bin/python3
"""Publishes an mDNS host name for an address through Avahi (D-Bus), as a
printer with a Bonjour name would announce itself, and keeps it published
until it is stopped. Used by the VM test (check 27): the runner's test
printer is not on the VM's multicast network (QEMU user network), so the
VM's own Avahi announces its name.

    mdns-publish.py NAME.local ADDRESS
"""

import sys

from gi.repository import Gio, GLib

IF_UNSPEC = -1
PROTO_INET = 0
PUBLISH_NO_REVERSE = 16


def publish(bus, name, address):
    server = Gio.DBusProxy.new_sync(bus, 0, None, "org.freedesktop.Avahi", "/",
                                    "org.freedesktop.Avahi.Server")
    path = server.call_sync("EntryGroupNew", None, 0, -1, None).unpack()[0]
    group = Gio.DBusProxy.new_sync(bus, 0, None, "org.freedesktop.Avahi", path,
                                   "org.freedesktop.Avahi.EntryGroup")
    group.call_sync("AddAddress", GLib.Variant("(iiuss)", (IF_UNSPEC, PROTO_INET, PUBLISH_NO_REVERSE,
                                                           name, address)), 0, -1, None)
    group.call_sync("Commit", None, 0, -1, None)
    print(f"published {name} -> {address}", flush=True)


def main():
    name, address = sys.argv[1], sys.argv[2]
    # Again whenever Avahi has restarted (Goldfish does that when automatic
    # discovery is switched off): a real printer in the network stays, too.
    Gio.bus_watch_name(Gio.BusType.SYSTEM, "org.freedesktop.Avahi", Gio.BusNameWatcherFlags.NONE,
                       lambda bus, _name, _owner: publish(bus, name, address), None)
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
