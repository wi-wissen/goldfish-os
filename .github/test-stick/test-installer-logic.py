#!/usr/bin/env python3
"""Quick tests of the installer's helpers, without a virtual machine. Run by
.github/workflows/build-stick.yml (job "checks") from the repository root:

    python3 .github/test-stick/test-installer-logic.py

- goldfish-disks: which disks the installer offers, with fake lsblk output
  (several disks, the stick, USB, Thunderbolt, memory cards, small disks).
- goldfish-config: the installer copies a good configuration package from
  the stick (BOM, CRLF, .json.txt names) and refuses broken files with
  file, line and reason in English and German, before anything else; a
  stick with only the goldfish.env of version 1 gets its own message.
  The device checks with the same goldfish_config.py. Also the conversion
  of version 1 settings (migration), the room list and the printer choice
  per room of rooms.json.
- inventory-add: header line, CRLF, the line of a failed earlier attempt is
  replaced, other lines stay.
- Texts: every text of goldfish-installer exists in English and German (for
  a school with LANGUAGES=en,... the installer speaks English), and the
  boot menu of the stick has English entries.
- Line wrapping: the installer's wrap() breaks every text at spaces to the
  console width (80 and 40 columns), keeps all words, and leaves the last
  column empty; texts printed without wrap() fit into 80 columns.

Prints PASS lines; exits with 1 at the first failure.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INSTALLER = os.path.join(REPO, "installer/rootfs/usr/libexec/goldfish-installer")
DEVICE_LIB = os.path.join(REPO, "system/usr/lib/goldfish")
GIB = 1024 ** 3


def fail(message):
    print(f"FAIL: {message}")
    sys.exit(1)


def check(condition, message):
    if not condition:
        fail(message)
    print(f"PASS: {message}")


# --- goldfish-disks ----------------------------------------------------------

def disk(name, size_gib, tran, rm=False, hotplug=False, ro=False, model="Disk", kind="disk"):
    return {"name": name, "path": f"/dev/{name}", "type": kind, "size": size_gib * GIB,
            "rm": rm, "hotplug": hotplug, "ro": ro, "tran": tran, "model": model}


def offered(devices, stick="/dev/sda", mmc_types=None):
    """Runs goldfish-disks on fake lsblk output; returns the device paths
    offered, in order, and the full output lines."""
    with tempfile.TemporaryDirectory() as tmp:
        sysfs = os.path.join(tmp, "sys")
        for name, kind in (mmc_types or {}).items():
            os.makedirs(os.path.join(sysfs, "block", name, "device"))
            with open(os.path.join(sysfs, "block", name, "device", "type"), "w") as f:
                f.write(kind + "\n")
        data = os.path.join(tmp, "lsblk.json")
        with open(data, "w") as f:
            json.dump({"blockdevices": devices}, f)
        result = subprocess.run(
            [sys.executable, "-I", os.path.join(INSTALLER, "goldfish-disks"), "--stick", stick,
             "--lsblk-json", data, "--sysfs", sysfs, "--no-device-check"],
            capture_output=True, text=True, check=True)
    lines = result.stdout.splitlines()
    return [line.split("\t")[0] for line in lines], lines


def test_disks():
    stick = disk("sda", 16, "usb", rm=True, model="SanDisk")
    paths, lines = offered([stick, disk("nvme0n1", 512, "nvme", model="Samsung SSD 980")])
    check(paths == ["/dev/nvme0n1"], "disks: one NVMe next to the stick is the only candidate")
    check(lines == ["/dev/nvme0n1\tSamsung SSD 980, 550 GB, NVMe"],
          "disks: description has model, size in GB and connection")

    paths, _ = offered([stick, disk("sdb", 1000, "sata"), disk("nvme1n1", 256, "nvme"),
                        disk("nvme0n1", 1000, "nvme")])
    check(paths == ["/dev/nvme0n1", "/dev/nvme1n1", "/dev/sdb"],
          "disks: several disks are all offered, NVMe first, then SATA, by name")

    paths, _ = offered([disk("sda", 58, "usb"), disk("sdb", 120, "sata")])
    check(paths == ["/dev/sdb"], "disks: a USB SSD with removable=0 is left out")

    paths, _ = offered([stick, disk("nvme0n1", 2000, "nvme", hotplug=True), disk("sdb", 240, "sata")])
    check(paths == ["/dev/sdb"], "disks: an NVMe disk in a Thunderbolt enclosure (HOTPLUG) is left out")

    paths, _ = offered([stick, disk("mmcblk0", 29, "mmc"), disk("mmcblk0boot0", 0, "mmc"),
                        disk("mmcblk1", 64, "mmc")], mmc_types={"mmcblk0": "MMC", "mmcblk1": "SD"})
    check(paths == ["/dev/mmcblk0"], "disks: eMMC is offered, its boot areas and an SD card are not")

    paths, _ = offered([stick, disk("mmcblk0", 14, "mmc")], mmc_types={"mmcblk0": "MMC"})
    check(paths == [], "disks: an eMMC below 20 GB is left out")

    paths, _ = offered([stick, disk("sdb", 240, None), disk("vda", 30, "virtio"),
                        disk("sr0", 1, "sata", kind="rom"), disk("zram0", 32, None),
                        disk("sdc", 500, "sata", ro=True)])
    check(paths == ["/dev/sdb", "/dev/vda"],
          "disks: no TRAN is fine; optical drives, zram and read-only disks are left out")

    paths, _ = offered([disk("sda", 58, "sata"), disk("nvme0n1", 256, "nvme")], stick="")
    check(paths == ["/dev/nvme0n1", "/dev/sda"], "disks: with an unknown stick, both disks are offered")

    old = [dict(disk("sda", 16, "usb"), rm="1", hotplug="1"), dict(disk("sdb", 240, "sata"), rm="0", hotplug="0")]
    paths, _ = offered(old)
    check(paths == ["/dev/sdb"], "disks: lsblk's older output with \"0\"/\"1\" is understood")

    with tempfile.TemporaryDirectory() as tmp:
        data = os.path.join(tmp, "lsblk.json")
        with open(data, "w") as f:
            json.dump({"blockdevices": [disk("nvme7n7", 512, "nvme")]}, f)
        result = subprocess.run(
            [sys.executable, "-I", os.path.join(INSTALLER, "goldfish-disks"), "--lsblk-json", data],
            capture_output=True, text=True, check=True)
    check(result.stdout == "" and "no block device" in result.stderr,
          "disks: a disk without a block device in /dev is left out")


# --- goldfish-config (installer) and goldfish_config (device) ------------------------

def run_config(*args, stdin=None):
    with tempfile.TemporaryDirectory() as lib:
        os.symlink(os.path.join(DEVICE_LIB, "goldfish_config.py"), os.path.join(lib, "goldfish_config.py"))
        result = subprocess.run(
            [sys.executable, "-I", os.path.join(INSTALLER, "goldfish-config"), *args],
            capture_output=True, text=True, input=stdin, env=dict(os.environ, GOLDFISH_INSTALLER_LIB=lib))
    if result.returncode not in (0, 1, 3):
        fail(f"goldfish-config {args[0]} crashed: {result.stderr}")
    return result.returncode, result.stdout.strip()


def write_stick(directory, files):
    for name in os.listdir(directory):
        os.remove(os.path.join(directory, name))
    for name, content in files.items():
        with open(os.path.join(directory, name), "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode())


# Notepad style: BOM and CRLF; network.json as Notepad's "Unicode" (UTF-16
# little endian with byte order mark).
def test_key():
    """An Ed25519 key made for this test only (classroom.json)."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "test", "-f", path],
                       check=True, stdin=subprocess.DEVNULL)
        with open(path, encoding="ascii") as f:
            return f.read()


GOOD_STICK = {
    "device.json": '\ufeff{\r\n  "version": 1,\r\n  "room": "204",\r\n  "number": "07",\r\n  "role": "teacher"\r\n}\r\n',
    "classroom.json": json.dumps({"version": 1, "private_key": test_key().replace("\n", "\r\n")}, indent=2),
    "network.json": '{"version": 1, "wifi": {"ssid": "Schul WLAN", "password": "pass #word", "hidden": true}}'
                    .encode("utf-16"),
    "admin.json": '{"version": 1, "password": "Geheim 123 lang", "root_password": "Tresor 123 lang"}',
    "apps.json.txt": '{"version": 1, "add": ["org.gnome.Characters"], "remove": ["org.gnome.Calculator"]}',
    "Desktop.JSON": '{"version": 1, "bookmarks": [{"title": "LernSax", "url": "https://www.lernsax.de"}],'
                    ' "wallpaper": "wallpaper.jpg", "pointer": {"touchpad_speed": 0.3}}',
    "wallpaper.jpg": b"\xff\xd8\xff\xe0" + b"\0" * 100,
    "rooms.json": '{"version": 1, "rooms": [{"name": "204", "printers": ["Room-204", "Staff"]},'
                  ' {"name": "Lab", "teacher_pc": "lab-01"}],'
                  ' "printers": [{"name": "Room-204", "uri": "ipp://192.168.10.25/ipp/print"},'
                  ' {"name": "Staff", "uri": "ipps://printer.school.example/ipp/print"}],'
                  ' "default_printers": ["Staff"]}',
    "netdrives.json": '{"version": 1, "services": [{"name": "Schulserver", "domain": "LOPSGY", "drives": ['
                      '{"name": "Eigene Dateien", "url": "smb://server/{user}$"},'
                      ' {"name": "Tausch", "url": "davs://cloud.example/tausch"}]}]}',
    "notes.txt": "unknown files are ignored",
}

# file contents -> (file, line, part of the English message). The trailing
# comma: Python 3.13 reports the comma's line, older versions the next one.
BAD_FILES = {
    "trailing comma": ({"device.json": '{\n  "version": 1,\n  "room": "204",\n}\n'}, "device.json", (3, 4), "comma"),
    "missing comma": ({"network.json": '{\n  "version": 1\n  "wifi": {"ssid": "x"}\n}'}, "network.json", 3, "comma"),
    "bad room": ({"device.json": '{"version": 1,\n "room": "R 2.04", "number": "07"}'}, "device.json", 2, "room"),
    "hidden as text": ({"network.json": '{"version": 1, "wifi": {\n"ssid": "Schule",\n"hidden": "yes"}}'},
                       "network.json", 3, "hidden"),
    "Wi-Fi password too short": ({"network.json": '{"version": 1, "wifi": {"ssid": "S",\n"password": "kurz"}}'},
                                 "network.json", 2, ""),
    "the example password": ({"admin.json": '{"version": 1, "password": "change-me"}'},
                             "admin.json", 1, "example"),
    "an admin password of 11 characters": ({"admin.json": '{"version": 1,\n"password": "elf-zeichen"}'},
                                           "admin.json", 2, "12 characters"),
    "admin.json without password": ({"admin.json": '{"version": 1}'}, "admin.json", 1, "password"),
    "secrets.json key in admin.json": ({"admin.json": '{"version": 1,\n"admin_password": "x"}'},
                                       "admin.json", (1, 2), ""),
    "SSID longer than 32 bytes": ({"network.json": '{"version": 1, "wifi": {"ssid": "' + "ü" * 17 + '"}}'},
                                  "network.json", 1, "32"),
    "ftp bookmark": ({"desktop.json": '{"version": 1, "bookmarks": [\n{"title": "F", "url": "ftp://x.org"}]}'},
                     "desktop.json", 2, ""),
    "wallpaper missing": ({"desktop.json": '{"version": 1,\n"wallpaper": "wallpaper.jpg"}'}, "desktop.json", 2, ""),
    "pointer speed 2": ({"desktop.json": '{"version": 1, "pointer": {\n"mouse_speed": 2}}'}, "desktop.json", 2, ""),
    "unknown key": ({"apps.json": '{"version": 1,\n"appz": []}'}, "apps.json", 2, "appz"),
    "bad Flatpak ID": ({"apps.json": '{"version": 1, "add": [\n"firefox"]}'}, "apps.json", 2, ""),
    "http flatpakref": ({"apps.json": '{"version": 1, "add": [\n"http://x.org/a.flatpakref"]}'}, "apps.json", 2, ""),
    "printer with http URI": ({"rooms.json": '{"version": 1, "printers": [{"name": "A",\n'
                                             '"uri": "http://10.0.0.5/"}]}'}, "rooms.json", 2, ""),
    "room with unknown printer": ({"rooms.json": '{"version": 1, "printers": [{"name": "A", "uri": '
                                                 '"ipp://p/ipp/print"}],\n"rooms": [{"name": "204", "printers": ["B"]}]}'},
                                  "rooms.json", 2, "B"),
    "default printer unknown": ({"rooms.json": '{"version": 1,\n"default_printers": ["B"]}'}, "rooms.json", 2, "B"),
    "room listed twice": ({"rooms.json": '{"version": 1, "rooms": [{"name": "204"},\n{"name": "204"}]}'},
                          "rooms.json", 2, "twice"),
    "room with a space": ({"rooms.json": '{"version": 1, "rooms": [\n{"name": "R 204"}]}'}, "rooms.json", 2, "R 204"),
    "rooms as an object (old form)": ({"rooms.json": '{"version": 1,\n"rooms": {"204": ["A"]}}'}, "rooms.json", 2, "rooms"),
    "netdrive with ftp": ({"netdrives.json": '{"version": 1, "services": [{"name": "S", "drives": [\n'
                                             '{"name": "D", "url": "ftp://s/x"}]}]}'},
                          "netdrives.json", 2, ""),
    "netdrives.json without version": ({"netdrives.json": '{\n"services": [{"name": "S", "drives": ['
                                                          '{"name": "D", "url": "smb://s/x"}]}]}'},
                                       "netdrives.json", 1, "version"),
    "netdrives.json without services": ({"netdrives.json": '{"version": 1,\n"drives": []}'},
                                        "netdrives.json", 2, "drives"),
    "netdrives.json with no service": ({"netdrives.json": '{"version": 1,\n"services": []}'},
                                       "netdrives.json", 2, "empty"),
    "old netdrives.json with ftp": ({"netdrives.json": '[{"name": "S", "drives": [\n{"name": "D", "url": "ftp://s/x"}]}]'},
                                    "netdrives.json", 2, ""),
    "netdrive with unknown placeholder": ({"netdrives.json": '[{"name": "S", "drives": [\n'
                                                             '{"name": "D", "url": "smb://s/{name}"}]}]'},
                                          "netdrives.json", 2, ""),
    # Refused like goldfish-netdrives --check does, which reads the stored file.
    "netdrive with unknown key": ({"netdrives.json": '[{"name": "S", "drives": [\n'
                                                     '{"name": "D", "url": "smb://s/x", "letter": "H"}]}]'},
                                  "netdrives.json", 2, "letter"),
    "netdrive with user name in url": ({"netdrives.json": '[{"name": "S", "drives": [\n'
                                                          '{"name": "D", "url": "smb://max@s/x"}]}]'},
                                       "netdrives.json", 2, ""),
    "version 2": ({"device.json": '{"version": 2, "room": "204", "number": "07"}'}, "device.json", 1, "version"),
    "unknown role": ({"device.json": '{"version": 1, "room": "204", "number": "07",\n"role": "lehrer"}'},
                     "device.json", 2, "teacher"),
    "the example school key": ({"classroom.json": '{"version": 1,\n"private_key": "generate-me"}'},
                               "classroom.json", 2, "example"),
    "school key with a public key": ({"classroom.json": '{"version": 1,\n"private_key": "ssh-ed25519 AAAA"}'},
                                     "classroom.json", 2, "BEGIN OPENSSH"),
    "school key without its line ends": ({"classroom.json": '{"version": 1,\n"private_key": "-----BEGIN OPENSSH '
                                                            'PRIVATE KEY----- b3BlbnNzaC1rZXktdjE -----END OPENSSH '
                                                            'PRIVATE KEY-----"}'},
                                         "classroom.json", 2, "BEGIN OPENSSH"),
    "classroom.json without the key": ({"classroom.json": '{"version": 1,\n"public_key": "x"}'},
                                       "classroom.json", (1, 2), "public_key"),
    "empty file": ({"network.json": ""}, "network.json", 0, "empty"),
    "UTF-16 without byte order mark": ({"device.json": '{"version": 1, "room": "204", "number": "07"}'
                                                       .encode("utf-16-le")},
                                       "device.json", 0, "byte order mark"),
}


def test_config():
    sys.path.insert(0, DEVICE_LIB)
    import goldfish_config as config
    with tempfile.TemporaryDirectory() as tmp:
        stick, target = os.path.join(tmp, "stick"), os.path.join(tmp, "setup")
        os.makedirs(stick)
        write_stick(stick, GOOD_STICK)
        code, out = run_config("copy", stick, target)
        files = sorted(os.listdir(target)) if os.path.isdir(target) else []
        check(code == 0 and files == ["admin.json", "apps.json", "classroom.json", "desktop.json", "device.json",
                                      "netdrives.json", "network.json", "rooms.json", "wallpaper.jpg"],
              f"config: a package with BOM, UTF-16 with BOM, CRLF, .json.txt and upper case names is copied ({out})")
        check(all(os.stat(os.path.join(target, f)).st_mode & 0o777 == 0o600 for f in files),
              "config: the copies in memory have mode 0600")
        check(run_config("get", target, "network", "wifi.hidden")[1] == "true" and
              run_config("get", target, "network", "wifi.password")[1] == "pass #word",
              "config: get reads a flag and a password with # and spaces")
        check(run_config("check-final", target)[0] == 0, "config: check-final accepts the complete package")
        code, out = run_config("rooms", target)
        check(code == 0 and out.splitlines() == ["204", "lab"],
              f"config: rooms lists the rooms of rooms.json in lower case, a room with an unknown key included ({out!r})")
        check(run_config("rooms", tmp)[1] == "", "config: rooms prints nothing without rooms.json")

        # The channel of a pre-release stick (build-stick.sh, image.env).
        run_config("default", target, "device", "updates", stdin="testing")
        check(run_config("get", target, "device", "updates")[1] == "testing" and
              run_config("get", target, "device", "room")[1] == "204" and run_config("check-final", target)[0] == 0,
              "config: default adds \"updates\": \"testing\" to a device.json without it and keeps the rest")
        for channel in ("stable", "2026.12.20.1"):
            run_config("set", target, "device", "updates", stdin=channel)
            run_config("default", target, "device", "updates", stdin="testing")
            check(run_config("get", target, "device", "updates")[1] == channel,
                  f"config: default leaves \"updates\": \"{channel}\" of the stick alone")
        os.remove(os.path.join(target, "device.json"))
        run_config("default", target, "device", "updates", stdin="testing")
        run_config("set", target, "device", "room", stdin="vr1")
        run_config("set", target, "device", "number", stdin="03")
        check(run_config("get", target, "device", "updates")[1] == "testing" and
              run_config("check-final", target)[0] == 0,
              "config: without device.json on the stick, default and the installer's answers make a valid one")
        os.remove(os.path.join(target, "device.json"))
        code, out = run_config("check-final", target)
        check(code == 1 and "device.json" in out, "config: check-final refuses a package without device.json")
        run_config("set", target, "device", "room", stdin="vr1")
        run_config("set", target, "device", "number", stdin="03")
        check(run_config("check-final", target)[0] == 0, "config: the installer's answers make device.json")
        check(run_config("get", target, "classroom", "private_key")[1].startswith("-----BEGIN OPENSSH PRIVATE KEY-----"),
              "config: classroom.json with the school key (CRLF) is copied")
        run_config("set", target, "device", "number", stdin="0-3")
        check(run_config("check-final", target)[0] == 1, "config: check-final refuses a bad number")
        run_config("set", target, "device", "number", stdin="03")
        os.remove(os.path.join(target, "admin.json"))
        code, out = run_config("check-final", target)
        check(code == 1 and "admin.json" in out, "config: check-final refuses a package without admin.json")
        run_config("set", target, "admin", "password", stdin="Typed in 12345")
        code, out = run_config("check-final", target)
        check(code == 1 and "root_password" in out, "config: check-final refuses a package without the main password")
        run_config("set", target, "admin", "root_password", stdin="Typed in 12345")
        check(run_config("check-final", target)[0] == 1, "config: check-final refuses the same password twice")
        run_config("set", target, "admin", "root_password", stdin="Typed in 67890")
        run_config("set", target, "network", "wifi.password", stdin="typed wifi")
        check(run_config("check-final", target)[0] == 0 and
              run_config("get", target, "network", "wifi.password")[1] == "typed wifi" and
              run_config("get", target, "network", "wifi.ssid")[1] == "Schul WLAN",
              "config: the typed passwords go to admin.json and network.json's wifi.password")

        for name, (files, file, line, part) in BAD_FILES.items():
            write_stick(stick, files)
            shutil.rmtree(target, ignore_errors=True)
            code, english = run_config("copy", stick, target)
            _, german = run_config("copy", stick, target, "--german")
            lines = line if isinstance(line, tuple) else (line,)
            where = [f"{file}, line {n}:" if n else f"{file}:" for n in lines]
            wo = [f"{file}, Zeile {n}:" if n else f"{file}:" for n in lines]
            check(code == 1 and not os.path.exists(target) and any(w in english for w in where)
                  and any(w in german for w in wo) and part.lower() in english.lower(),
                  f"config: refuses {name} -> {english!r} / {german!r}")

        # All problems of all files at once.
        write_stick(stick, {"device.json": BAD_FILES["bad room"][0]["device.json"],
                            "rooms.json": BAD_FILES["printer with http URI"][0]["rooms.json"]})
        code, out = run_config("copy", stick, target)
        check(code == 1 and "device.json" in out and "rooms.json" in out,
              "config: problems of several files are listed together")

        write_stick(stick, {"goldfish.env": "ADMIN_PASSWORD=Geheim123\n"})
        code, out = run_config("copy", stick, target, "--german")
        check(code == 3 and "examples" in out, f"config: a stick with only goldfish.env of version 1 gets its own message ({out})")

        write_stick(stick, {})
        shutil.rmtree(target, ignore_errors=True)
        code, out = run_config("copy", stick, target)
        check(code == 0, "config: a stick without any file is fine (the installer asks)")

    # Version 1 settings (old stick, device.env of an installed device).
    package = config.package_from_env({"ROOM": "r101", "NUMBER": "07", "WIFI_SSID": "Schule", "WIFI_HIDDEN": "yes",
                                       "ADMIN_PASSWORD": "Geheim123-lang", "WIFI_PASSWORD": "",
                                       "BOOKMARKS": "LernSax|https://www.lernsax.de; Plan|https://example.org/plan"},
                                      "wallpaper.jpg")
    check(package["device"] == {"version": 1, "room": "r101", "number": "07"} and
          package["network"]["wifi"] == {"ssid": "Schule", "hidden": True, "password": ""} and
          package["admin"] == {"version": 1, "password": "Geheim123-lang"} and
          [b["title"] for b in package["desktop"]["bookmarks"]] == ["LernSax", "Plan"] and
          package["desktop"]["wallpaper"] == "wallpaper.jpg",
          "config: version 1 settings convert to device, network (with the Wi-Fi password), admin and desktop")
    check(config.stored_network(package["network"])["wifi"] == {"ssid": "Schule", "hidden": True} and
          "password" in package["network"]["wifi"],
          "config: network.json is stored on the device without the Wi-Fi password")
    for topic in ("device", "network", "admin"):
        config.check_data(topic, package[topic])
    check(config.package_from_env({"WIFI_SSID": ""})["network"] == {"version": 1},
          "config: WIFI_SSID=\"\" converts to network.json without Wi-Fi")

    rooms = json.loads(GOOD_STICK["rooms.json"])
    check([p["name"] for p in config.printers_for_room(rooms, "204")] == ["Room-204", "Staff"] and
          [p["name"] for p in config.printers_for_room(rooms, "lab")] == [] and
          [p["name"] for p in config.printers_for_room(rooms, "101")] == ["Staff"] and
          [p["name"] for p in config.printers_for_room({"printers": rooms["printers"]}, "101")] == [],
          "config: printers per room, a listed room without printers, default_printers for another room, "
          "none without default_printers")
    check(config.printers_from_rooms(rooms) and not config.printers_from_rooms(None) and
          not config.printers_from_rooms({"version": 1, "rooms": [{"name": "r1"}]}) and
          not config.printers_from_rooms({"version": 1, "rooms": [{"name": "r1"}], "printers": []}),
          "config: printer discovery is off only while rooms.json lists printers (rooms only: on)")
    check(config.check_data("rooms", {"version": 1, "printers": [
              {"name": "Lehrerzimmer", "uri": "ipp://hp-lehrerzimmer.local/ipp/print"}]}) is None,
          "config: a printer by its Bonjour (mDNS) name ipp://NAME.local/... is accepted")
    # netdrives.json: the bare list of services of the time before "version"
    # is still read, by the installer, the device and My files.
    services = json.loads(GOOD_STICK["netdrives.json"])["services"]
    check(config.check_data("netdrives", services) is None and
          config.netdrive_services(services) == services and
          config.netdrive_services({"version": 1, "services": services}) == services and
          config.netdrive_services(None) == [],
          "config: netdrives.json as {version, services} and as the old bare list are accepted and read alike")
    with tempfile.TemporaryDirectory() as tmp:
        drives = '[{"name": "D", "url": "davs://Cloud.Example:8443/Dav/{user}/"}, {"name": "E", "url": "smb://SRV/Home$"}]'
        urls = []
        for text in ('{"version": 1, "services": [{"name": "S", "drives": ' + drives + '}]}',
                     '[{"name": "S", "drives": ' + drives + '}]'):
            write_stick(tmp, {"netdrives.json": text})
            urls.append([d["url"] for d in config.netdrive_services(
                config.read_package(tmp, ("netdrives",))["netdrives"])[0]["drives"]])
        check(urls == [["davs://cloud.example:8443/Dav/{user}/", "smb://srv/Home$"]] * 2,
              f"config: a package's netdrives.json is read with the servers' names in lower case, the rest as written ({urls})")
    netdrives_tool = os.path.join(REPO, "netdrives/goldfish-netdrives")
    if os.path.exists(netdrives_tool):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = []
            for number, data in enumerate((services, {"version": 1, "services": services},
                                           {"version": 2, "services": services}, {"services": services})):
                path = os.path.join(tmp, f"{number}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
                result = subprocess.run([sys.executable, "-I", netdrives_tool, "--check", path],
                                        capture_output=True, text=True)
                outputs.append((result.returncode, result.stdout.strip()))
            check([code for code, _ in outputs] == [0, 0, 1, 1] and outputs[0] == outputs[1],
                  f"My files: --check reads the old list and {{version, services}} alike, refuses another version ({outputs})")
    # {user} in a drive's name: accepted by the installer and by My files.
    named = {"version": 1, "services": [{"name": "S", "drives": [{"name": "{user}", "url": "smb://srv/{user}$"}]}]}
    check(config.check_data("netdrives", named) is None,
          "config: a drive named \"{user}\" (the signed-in account's name) is accepted")
    if os.path.exists(netdrives_tool):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "named.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(named, f)
            result = subprocess.run([sys.executable, "-I", netdrives_tool, "--check", path],
                                    capture_output=True, text=True)
            check(result.returncode == 0, f"My files: --check accepts a drive named \"{{user}}\" ({result.stdout}{result.stderr})")
    apps = {"version": 1, "add": ["org.gnome.Characters"], "remove": ["org.gnome.Calculator"]}
    with tempfile.NamedTemporaryFile("w", suffix=".list") as image_list:
        image_list.write("# image\norg.mozilla.firefox\norg.gnome.Calculator\n")
        image_list.flush()
        entries, origin = config.effective_app_entries(apps, image_list.name)
        check(entries == ["org.mozilla.firefox", "org.gnome.Characters"] and origin == "apps.json+image",
              f"config: apps.json add/remove change the image's list ({entries}, {origin})")
        entries, origin = config.effective_app_entries(None, image_list.name)
        check(origin == "image" and "org.gnome.Calculator" in entries, "config: without apps.json the image's list")
    # The desktop layout: the taskbar without desktop.json, without "layout"
    # and for a value the checks would refuse; the layouts in config/ set
    # the same keys apart from Dash to Dock's own.
    with tempfile.TemporaryDirectory() as tmp:
        layouts = [config.device_layout(tmp)]
        for desktop in ({"version": 1}, {"version": 1, "layout": "dock"}, {"version": 1, "layout": "Dock"}):
            with open(os.path.join(tmp, "desktop.json"), "w", encoding="utf-8") as f:
                json.dump(desktop, f)
            layouts.append(config.device_layout(tmp))
        check(layouts == ["taskbar", "taskbar", "dock", "taskbar"],
              f"config: the layout is the taskbar unless desktop.json says \"dock\" ({layouts})")
    try:
        config.check_data("desktop", {"version": 1, "layout": "Dock"})
        refused = False
    except config.ConfigError:
        refused = True
    check(refused, "config: desktop.json with another layout than taskbar or dock is refused")
    layouts_dir = os.path.join(REPO, "config/dconf/layouts")
    check("dash-to-dock@micxgx.gmail.com" in config.layout_keyfile("dock", layouts_dir) and
          "dash-to-panel@jderose9.github.com" in config.layout_keyfile("taskbar", layouts_dir),
          "config: layout_keyfile gives the dock's and the taskbar's settings")
    # The live switch of an account's own layout: the first step keeps only
    # the extensions both layouts share, the rest of the keyfile unchanged.
    for name in config.LAYOUTS:
        first = config.layout_switch_keyfile(name, layouts_dir)
        full = config.layout_keyfile(name, layouts_dir)
        check(all(uuid not in first for uuid in ("dash-to-panel@", "arcmenu@", "dash-to-dock@")) and
              "tiling-assistant@leleat-on-github" in first and
              [line for line in first.splitlines() if not line.startswith("enabled-extensions=")] ==
              [line for line in full.splitlines() if not line.startswith("enabled-extensions=")],
              f"config: the first step of switching to {name} turns off only the layouts' own extensions")
    with tempfile.TemporaryDirectory() as tmp:
        booted = [config.booted_layout(os.path.join(tmp, "none"))]
        for text in ("dock\n", "taskbar\n", "Dock\n"):
            with open(os.path.join(tmp, "layout"), "w", encoding="utf-8") as f:
                f.write(text)
            booted.append(config.booted_layout(os.path.join(tmp, "layout")))
        check(booted == ["taskbar", "dock", "taskbar", "taskbar"],
              f"config: the booted layout is the taskbar unless the boot wrote \"dock\" ({booted})")


# --- inventory-add ---------------------------------------------------------------

def test_inventory():
    tool = os.path.join(INSTALLER, "inventory-add")
    header = "name;room;number;mac_wired;mac_wireless;serial;date;image_version\r\n"
    first = "vr1-03;vr1;03;52:54:00:12:34:56;;GF-1;2026-12-12;2026.12.12.1"
    other = "vr1-04;vr1;04;52:54:00:12:34:57;;GF-2;2026-12-12;2026.12.12.1"
    retry = "vr1-03;vr1;03;52:54:00:12:34:56;;GF-1;2026-12-12;2026.12.12.2"
    renamed = "vr2-01;vr2;01;52:54:00:12:34:56;;GF-1;2026-12-12;2026.12.12.2"
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "inventory.csv")

        def add(line):
            subprocess.run(["bash", tool, path, ";", line], check=True, capture_output=True)
            with open(path, "rb") as f:
                return f.read().decode()

        check(add(first) == header + first + "\r\n", "inventory: new file gets the header and a CRLF line")
        check(add(other) == header + first + "\r\n" + other + "\r\n", "inventory: a second device is appended")
        check(add(retry) == header + other + "\r\n" + retry + "\r\n",
              "inventory: a second attempt for the same device and name replaces the earlier line")
        check(add(renamed) == header + other + "\r\n" + retry + "\r\n" + renamed + "\r\n",
              "inventory: the same device under another name gets its own line")
        with open(path, "ab") as f:
            f.write(b"note without line end")
        check(add(first).endswith("note without line end\r\n" + first + "\r\n"),
              "inventory: a last line without line end is ended first")


# --- English and German texts ---------------------------------------------------------

def test_texts():
    import re
    with open(os.path.join(INSTALLER, "goldfish-installer"), encoding="utf-8") as f:
        script = f.read()
    calls = len(re.findall(r'(?<![\w$-])t "', script))
    pairs = re.findall(r'(?<![\w$-])t "((?:[^"\\]|\\.)*)"[ \t]*(?:\\\n[ \t]*)?"((?:[^"\\]|\\.)*)"', script)
    check(calls > 30 and len(pairs) == calls,
          f"texts: all {calls} texts of the installer have an English and a German version")
    german_only = [english for english, german in pairs
                   if not english.strip() or re.search(r"[äöüÄÖÜß]", english)]
    check(not german_only, "texts: no English text is empty or contains German letters")
    with open(os.path.join(REPO, "installer/build-stick.sh"), encoding="utf-8") as f:
        build = f.read()
    check('entry_stick="Install from this stick" entry_network="Install over the network"' in build,
          "texts: the boot menu has English entries for LANGUAGES that do not start with de")
    if os.environ.get("GOLDFISH_TEXTS_OUT"):
        with open(os.environ["GOLDFISH_TEXTS_OUT"], "w", encoding="utf-8") as f:
            for english, german in pairs:
                f.write(f"{english}\n    {german}\n")


# --- Line wrapping ---------------------------------------------------------------------

def installer_texts(script):
    """(english, german, wrapped) for every t "..." "..." of the installer;
    wrapped: printed through say, wrap or fail."""
    import re
    pattern = re.compile(r'(?<![\w$-])t "((?:[^"\\]|\\.)*)"[ \t]*(?:\\\n[ \t]*)?"((?:[^"\\]|\\.)*)"')
    for match in pattern.finditer(script):
        prefix = script[script.rfind("\n", 0, match.start()) + 1:match.start()]
        wrapped = re.search(r'(say|fail|wrap \d+) "\$\($', prefix) is not None
        yield match.group(1), match.group(2), wrapped


def test_wrap():
    import re
    with open(os.path.join(INSTALLER, "goldfish-installer"), encoding="utf-8") as f:
        script = f.read()
    m = re.search(r"^wrap\(\) \{.*?^\}$", script, re.S | re.M)
    check(m is not None, "wrap: goldfish-installer has a function wrap()")
    texts = [text.replace('\\"', '"') for english, german, wrapped in installer_texts(script)
             if wrapped for text in (english, german)]
    texts.append("Ein " + "x" * 100 + " zu langes Wort, und danach   mehrere   Leerzeichen.")
    texts.append("Zwei Absätze:\nder zweite beginnt auf einer neuen Zeile.")
    env = dict(os.environ, LC_ALL="C.UTF-8")
    for columns in (80, 40):
        for indent in (0, 2):
            for text in texts:
                out = subprocess.run(
                    ["bash", "-c", m.group(0) + '\ncolumns=$1; wrap "$2" "$3"', "_", str(columns), str(indent), text],
                    capture_output=True, text=True, check=True, env=env).stdout
                lines = out.rstrip("\n").split("\n")
                if any(len(line) > columns - 1 for line in lines):
                    fail(f"wrap: a line is longer than {columns - 1} characters: {lines}")
                if any(line and not line.startswith(" " * indent) for line in lines):
                    fail(f"wrap: a line is not indented by {indent}: {lines}")
                if "".join(out.split()) != "".join(text.split()):
                    fail(f"wrap: characters were lost or added: {text!r} -> {out!r}")
                # No word is split, unless it is longer than a line.
                words = set(text.split())
                if all(len(word) < columns - 1 - indent for word in words) and \
                        any(word not in words for line in lines for word in line.split()):
                    fail(f"wrap: a word was split: {lines}")
                if text.count("\n") and len(lines) < text.count("\n") + 1:
                    fail(f"wrap: a line break of the text was lost: {lines}")
    print(f"PASS: wrap: {len(texts)} texts wrapped at spaces to 80 and 40 columns, "
          "nothing lost, last column empty, indentation kept")
    long_texts = [text for english, german, wrapped in installer_texts(script)
                  if not wrapped for text in (english, german) if len(text) > 74]
    check(not long_texts, f"wrap: texts printed without wrap() fit into 80 columns {long_texts}")


# --- Boot menu of the network stick ---------------------------------------------------

def test_netstick_menu():
    """The network stick's menu: build-stick.sh's own sed command removes the
    entry "stick" from grub.cfg.in and keeps the network entry."""
    import re
    with open(os.path.join(REPO, "installer/build-stick.sh"), encoding="utf-8") as f:
        build = f.read()
    m = re.search(r"^sed '([^']*)' \"\$work/grub-full.cfg\" > \"\$work/grub-network.cfg\"$", build, re.M)
    check(m is not None, "network stick: build-stick.sh derives grub-network.cfg from grub-full.cfg with sed")
    with open(os.path.join(REPO, "installer/stick/grub.cfg.in"), encoding="utf-8") as f:
        menu = f.read().replace("@ENTRY_STICK@", "Install from this stick").replace("@ENTRY_NETWORK@", "Install over the network")
    out = subprocess.run(["sed", m.group(1)], input=menu, capture_output=True, text=True, check=True).stdout
    check("goldfish.source=stick" in menu and "goldfish.source=stick" not in out and "--id stick" not in out,
          "network stick: the boot menu has no entry \"Install from this stick\"")
    check(out.count("menuentry ") == 1 and "goldfish.source=network" in out and "set default=0" in out,
          "network stick: the boot menu keeps the network entry as its only and default entry")


if __name__ == "__main__":
    test_texts()
    test_wrap()
    test_disks()
    test_config()
    test_inventory()
    test_netstick_menu()
    print("All installer logic tests passed.")
