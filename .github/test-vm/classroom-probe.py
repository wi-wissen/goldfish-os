#!/usr/bin/python3
"""Test helper for the classroom management (classroom-test.sh, check 32).

    classroom-probe.py discover [SECONDS]
        in the VM: the services _goldfish-classroom._tcp that Avahi finds,
        resolved, as JSON lines {"name", "address", "port", "txt"}
    classroom-probe.py link NAME ADDRESS OUT ACTION...
        (with ADMIN_PASSWORD in the environment through
        goldfish-classroom-unlock, as on a pupil device)
        in the VM, as root: drives goldfish-classroom-link as the app does
    classroom-probe.py socket
        in the VM, as guest: sends "lock" to goldfish-classroomd's control
        socket, which serves only the SSH sessions' system user, and prints
        the answer
    classroom-probe.py peer KEY NAME PORT OUT ACTION...
        on the runner: a controlling device of its own, with ssh and the
        school key, through the VM's forwarded port 47100 (so the
        connection comes from the network, 10.0.2.2, through the firewall)

ACTION: wait:SECONDS, lock, unlock; send:JSON (any message to the device,
e.g. send:{"cmd":"internet","on":true}); wake (link only: Wake-on-LAN for
NAME). Every message that comes back is printed as a JSON line; pictures are
saved as OUT/<kind>-NNN.webp.
The last line is a summary {"summary": {...}}.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time

for lib in ("/usr/lib/goldfish", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../classroom")):
    if os.path.exists(os.path.join(lib, "goldfish_classroom.py")):
        sys.path.insert(0, lib)
        break
import goldfish_classroom as gc  # noqa: E402


def discover(seconds):
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    loop = GLib.MainLoop()
    found = []

    def call(path, interface, method, args, reply):
        return bus.call_sync("org.freedesktop.Avahi", path, interface, method, args,
                             GLib.VariantType(reply), Gio.DBusCallFlags.NONE, 5000, None).unpack()

    def on_item(_c, _s, _p, _i, _m, params):
        interface, protocol, name, stype, domain, _flags = params.unpack()
        try:
            r = call("/", "org.freedesktop.Avahi.Server", "ResolveService",
                     GLib.Variant("(iisssiu)", (interface, protocol, name, stype, domain, 0, 0)),
                     "(iissssisqaayu)")
        except GLib.Error as error:
            print(json.dumps({"name": name, "error": error.message}), flush=True)
            return
        txt = dict(bytes(t).decode("utf-8", "replace").partition("=")[::2] for t in r[9])
        entry = {"name": name, "address": r[7], "port": r[8], "txt": txt}
        if entry not in found:
            found.append(entry)
            print(json.dumps(entry), flush=True)

    path = call("/", "org.freedesktop.Avahi.Server2", "ServiceBrowserPrepare",
                GLib.Variant("(iissu)", (-1, 0, gc.SERVICE_TYPE, "local", 0)), "(o)")[0]
    bus.signal_subscribe("org.freedesktop.Avahi", "org.freedesktop.Avahi.ServiceBrowser", "ItemNew",
                         path, None, Gio.DBusSignalFlags.NONE, on_item)
    call(path, "org.freedesktop.Avahi.ServiceBrowser", "Start", None, "()")
    GLib.timeout_add_seconds(seconds, loop.quit)
    loop.run()
    print(json.dumps({"summary": {"found": len(found)}}), flush=True)


def drive(process, name, out, actions, connect=None):
    """Sends ACTIONS to PROCESS (stdin/stdout in the message format) and
    prints what comes back."""
    os.makedirs(out, exist_ok=True)
    events, start = [], time.time()

    def read():
        reader = gc.Reader()
        while True:
            data = process.stdout.read1(1 << 20)
            if not data:
                break
            for header, payload in reader.feed(data):
                header = dict(header)
                header["t"] = round(time.time() - start, 1)
                if payload is not None:
                    n = sum(1 for e in events if e.get("type") == "frame" and e.get("kind") == header.get("kind"))
                    ext = "webp" if payload[:4] == b"RIFF" and payload[8:12] == b"WEBP" else "jpg"
                    path = os.path.join(out, f"{header.get('kind')}-{n:03d}.{ext}")
                    with open(path, "wb") as f:
                        f.write(payload)
                    header["file"] = path
                events.append(header)
                if header.get("type") != "frame":
                    print(json.dumps(header), flush=True)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()

    def send(message):
        if connect:      # through goldfish-classroom-link
            message = {"cmd": "send", "name": name, "message": message}
        try:
            process.stdin.write(gc.encode(message))
            process.stdin.flush()
        except BrokenPipeError:   # refused: ssh has ended
            pass

    if connect:
        process.stdin.write(gc.encode(connect))
        process.stdin.flush()
    for action in actions:
        if action.startswith("wait:"):
            time.sleep(float(action[5:]))
        elif action in ("lock", "unlock"):
            send({"cmd": action})
        elif action.startswith("send:"):
            send(json.loads(action[5:]))
        elif action == "wake" and connect:
            process.stdin.write(gc.encode({"cmd": "wake", "name": name}))
            process.stdin.flush()
    try:
        process.stdin.close()
    except BrokenPipeError:
        pass
    try:
        process.wait(timeout=15)
    except subprocess.TimeoutExpired:
        process.kill()
    reader.join(timeout=5)
    states = [e for e in events if e.get("type") == "state"]
    print(json.dumps({"summary": {
        "thumbs": sum(1 for e in events if e.get("kind") == "thumb"),
        "types": sorted({e["type"] for e in events}),
        "locked": [s.get("locked") for s in states],
        "pictures": [s.get("picture") for s in states],
        "closed": [e.get("reason") for e in events if e.get("type") == "closed"],
        "exit": process.returncode}}), flush=True)


def main(args):
    if args[:1] == ["discover"]:
        discover(int(args[1]) if len(args) > 1 else 6)
    elif args[:1] == ["socket"]:
        import socket
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(gc.CONTROL_SOCKET)
            sock.sendall(gc.encode({"cmd": "lock"}))
            print("socket answer:", sock.recv(100) or "closed")
        except OSError as error:
            print("socket answer: refused,", error)
    elif args[:1] == ["link"] and len(args) >= 4:
        name, address, out = args[1:4]
        password = os.environ.get("ADMIN_PASSWORD")
        process = subprocess.Popen([gc.LIBEXEC + ("/goldfish-classroom-unlock" if password else "/goldfish-classroom-link")],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if password:
            process.stdin.write(password.encode() + b"\n")
            process.stdin.flush()
        drive(process, name, out, args[4:],
              connect={"cmd": "connect", "name": name, "address": address, "port": gc.SSH_PORT})
    elif args[:1] == ["peer"] and len(args) >= 5:
        key, name, port, out = args[1:5]
        public = subprocess.run(["ssh-keygen", "-y", "-f", key], capture_output=True, text=True,
                                check=True).stdout.strip()
        with tempfile.NamedTemporaryFile("w", suffix=".known_hosts", delete=False) as known:
            known.write(f"@cert-authority * {public}\n")
        process = subprocess.Popen(
            ["ssh", "-F", "none", "-T", "-x", "-a", "-i", key, "-o", "IdentitiesOnly=yes",
             "-o", "IdentityAgent=none", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
             "-o", f"UserKnownHostsFile={known.name}", "-o", "GlobalKnownHostsFile=/dev/null",
             "-o", f"HostKeyAlias={name}", "-o", "CheckHostIP=no", "-o", "LogLevel=ERROR",
             "-p", port, "-l", gc.SSH_USER, "127.0.0.1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            drive(process, name, out, args[5:])
        finally:
            os.unlink(known.name)
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
