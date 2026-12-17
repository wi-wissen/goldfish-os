"""Switching devices on over the network (Wake-on-LAN) for the classroom
management (classroom/).

A pupil device tells the controlling device the MAC addresses of its wired
network interfaces (goldfish-classroomd, in its "state" message). The root
helper of the app Klassenraum (goldfish-classroom-link) keeps them in
/var/lib/goldfish-classroom/devices.json, with the device's room and seat:
the shared account of a teacher PC is reset at every boot, /var/lib is not.
The app shows the devices of that list that are not in the network as
"Ausgeschaltet oder nicht im Netz", and can switch them on: the helper sends
the magic packet (6 bytes 0xff, then the MAC address 16 times) as a UDP
broadcast to port 9 on every network interface with an IPv4 address.

The device must allow it: Wake-on-LAN switched on in its firmware (BIOS or
UEFI setup), and on the interface (NetworkManager's ethernet.wake-on-lan,
see classroom/system/90-goldfish-classroom-wol.conf).
"""

import ipaddress
import json
import os
import re
import socket
import subprocess
import threading
import time

KNOWN_DIR = "/var/lib/goldfish-classroom"
KNOWN_FILE = KNOWN_DIR + "/devices.json"
WOL_PORT = 9
MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
NAME = re.compile(r"^[a-z0-9]+-[a-z0-9]+$")
SHORT = re.compile(r"^[a-z0-9._-]{0,32}$")
# A device not seen for this long is left out of the list.
FORGET_SECONDS = 365 * 24 * 3600
ARPHRD_ETHER = 1


def valid_mac(text):
    return isinstance(text, str) and bool(MAC.match(text)) and text not in ("00:00:00:00:00:00",
                                                                        "ff:ff:ff:ff:ff:ff")


def wired_macs(sys_net="/sys/class/net"):
    """The MAC addresses of the wired network interfaces of this device:
    Ethernet interfaces of a real network card (with a "device" link), not
    Wi-Fi. The card's permanent address first (ethtool -P; the one its
    Wake-on-LAN listens for), then the current one if it differs."""
    found = []
    try:
        names = sorted(os.listdir(sys_net))
    except OSError:
        return found
    for name in names:
        base = os.path.join(sys_net, name)
        try:
            with open(os.path.join(base, "type"), encoding="ascii") as f:
                if int(f.read().strip()) != ARPHRD_ETHER:
                    continue
            with open(os.path.join(base, "address"), encoding="ascii") as f:
                current = f.read().strip().lower()
        except (OSError, ValueError):
            continue
        if not os.path.exists(os.path.join(base, "device")) or os.path.exists(os.path.join(base, "wireless")) \
                or os.path.exists(os.path.join(base, "phy80211")):
            continue
        addresses = []
        try:
            out = subprocess.run(["ethtool", "-P", name], capture_output=True, text=True, timeout=5).stdout
            match = re.search(r"([0-9a-fA-F]{2}(:[0-9a-fA-F]{2}){5})", out)
            if match:
                addresses.append(match.group(1).lower())
        except (OSError, subprocess.SubprocessError):
            pass
        addresses.append(current)
        for address in addresses:
            if valid_mac(address) and address not in found:
                found.append(address)
    return found


def magic_packet(mac):
    """The Wake-on-LAN magic packet for MAC ("aa:bb:cc:dd:ee:ff")."""
    if not valid_mac(mac):
        raise ValueError(f"not a MAC address: {mac!r}")
    return b"\xff" * 6 + bytes.fromhex(mac.replace(":", "")) * 16


def broadcast_targets():
    """[(interface, broadcast address)] of the interfaces that are up and
    have an IPv4 address (ip -j addr), loopback left out."""
    try:
        out = subprocess.run(["ip", "-j", "-4", "addr", "show", "up"], capture_output=True, text=True,
                             timeout=5).stdout
        interfaces = json.loads(out or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    targets = []
    for interface in interfaces:
        if "LOOPBACK" in interface.get("flags", []):
            continue
        for address in interface.get("addr_info", []):
            if address.get("family") != "inet":
                continue
            broadcast = address.get("broadcast")
            if not broadcast:
                try:
                    broadcast = str(ipaddress.ip_interface(f"{address['local']}/{address['prefixlen']}")
                                    .network.broadcast_address)
                except (KeyError, ValueError):
                    continue
            targets.append((interface["ifname"], broadcast))
    return targets


def send_magic(macs, targets=None, port=WOL_PORT):
    """Sends the magic packet of every address in MACS on every interface
    (bound to it, so that each network gets it): to the limited broadcast
    255.255.255.255 and to the interface's own broadcast address. Returns
    the number of packets sent. Binding to an interface needs root."""
    sent = 0
    for interface, broadcast in (targets if targets is not None else broadcast_targets()):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, interface.encode())
            except OSError:
                pass
            for mac in macs:
                packet = magic_packet(mac)
                for address in dict.fromkeys(("255.255.255.255", broadcast)):
                    try:
                        sock.sendto(packet, (address, port))
                        sent += 1
                    except OSError:
                        pass
        finally:
            sock.close()
    return sent


class Known:
    """The devices a teacher PC has seen (KNOWN_FILE, root only), by name:
    {"room", "seat", "macs", "seen" (Unix time)}."""

    def __init__(self, path=KNOWN_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.devices = {}
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            for name, entry in data.get("devices", {}).items():
                entry = self.clean(name, entry)
                if entry:
                    self.devices[name] = entry
        except (OSError, ValueError, AttributeError):
            pass

    @staticmethod
    def clean(name, entry):
        """ENTRY with checked values, or None."""
        if not isinstance(name, str) or not NAME.match(name) or not isinstance(entry, dict):
            return None
        room, seat = str(entry.get("room", "")).lower(), str(entry.get("seat", "")).lower()
        macs = [m for m in entry.get("macs", []) if valid_mac(m)][:4] if isinstance(entry.get("macs"), list) else []
        seen = entry.get("seen", 0)
        if not SHORT.match(room) or not SHORT.match(seat) or not macs or not isinstance(seen, (int, float)):
            return None
        if seen < time.time() - FORGET_SECONDS:
            return None
        return {"room": room, "seat": seat, "macs": macs, "seen": int(seen)}

    def update(self, name, room, seat, macs):
        """Records what a connected device says about itself; writes the file
        when something changed (or once a day for "seen")."""
        entry = self.clean(name, {"room": room, "seat": seat, "macs": macs, "seen": time.time()})
        if not entry:
            return False
        with self.lock:
            old = self.devices.get(name)
            if old and {k: v for k, v in old.items() if k != "seen"} == \
                    {k: v for k, v in entry.items() if k != "seen"} and entry["seen"] - old["seen"] < 86400:
                return False
            self.devices[name] = entry
            self.save()
        return True

    def save(self):
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        tmp = self.path + ".new"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "devices": self.devices}, f, indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    def macs(self, name):
        with self.lock:
            entry = self.devices.get(name)
            return list(entry["macs"]) if entry else []

    def listing(self):
        """[{"name", "room", "seat"}] for the app (no MAC addresses)."""
        with self.lock:
            return [{"name": n, "room": e["room"], "seat": e["seat"]} for n, e in sorted(self.devices.items())]
