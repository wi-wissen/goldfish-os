#!/usr/bin/env python3
"""Quick tests of the installer's helpers, without a virtual machine. Run by
.github/workflows/build-stick.yml (job "checks") from the repository root:

    python3 .github/test-stick/test-installer-logic.py

- goldfish-disks: which disks the installer offers, with fake lsblk output
  (several disks, the stick, USB, Thunderbolt, memory cards, small disks).
- goldfish-env: the same bad goldfish.env files are refused by the
  installer (goldfish-env check) and by the device (check() of
  goldfish-apply-setup); good files pass both. Also UTF-16 files and
  unquoted values cut at " #".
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

import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
INSTALLER = os.path.join(REPO, "installer/rootfs/usr/libexec/goldfish-installer")
DEVICE_LIB = os.path.join(REPO, "system/usr/lib/goldfish")
APPLY_SETUP = os.path.join(REPO, "system/usr/libexec/goldfish/goldfish-apply-setup")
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


# --- goldfish-env and the device's check -----------------------------------------

def device_check_module():
    sys.path.insert(0, DEVICE_LIB)
    loader = importlib.machinery.SourceFileLoader("goldfish_apply_setup_test", APPLY_SETUP)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.user_exists = lambda name: False  # a freshly installed device
    module.saved_wifi_psk = lambda: None
    return module


def installer_check(path, final=False):
    with tempfile.TemporaryDirectory() as lib:
        os.symlink(os.path.join(DEVICE_LIB, "goldfish_common.py"), os.path.join(lib, "goldfish_common.py"))
        os.symlink(APPLY_SETUP, os.path.join(lib, "goldfish-apply-setup"))
        result = subprocess.run(
            [sys.executable, "-I", os.path.join(INSTALLER, "goldfish-env"),
             "check-final" if final else "check", path],
            capture_output=True, text=True, env=dict(os.environ, GOLDFISH_INSTALLER_LIB=lib))
    if result.returncode not in (0, 1):
        fail(f"goldfish-env check crashed: {result.stderr}")
    return result.returncode == 0, result.stdout.strip()


def device_accepts(device, path):
    from goldfish_common import parse_env_text, read_text_file
    try:
        device.check(parse_env_text(read_text_file(path)))
        return True, ""
    except device.SetupError as error:
        return False, str(error)


GOOD = 'ADMIN_PASSWORD="Geheim 123"\r\nWIFI_SSID="Schul WLAN"\r\nWIFI_PASSWORD="pass #word"\r\n'
BAD_FOR_BOTH = {
    "WALLPAPER=wallpaper.jpg": GOOD + "WALLPAPER=wallpaper.jpg\r\n",
    "WIFI_PASSWORD too short": 'ADMIN_PASSWORD=Geheim123\nWIFI_SSID=Schule\nWIFI_PASSWORD=kurz\n',
    "WIFI_PASSWORD missing": 'ADMIN_PASSWORD=Geheim123\nWIFI_SSID=Schule\n',
    "ADMIN_PASSWORD missing": 'WIFI_SSID=Schule\nWIFI_PASSWORD=""\n',
    "SSID longer than 32 bytes": 'ADMIN_PASSWORD=Geheim123\nWIFI_SSID="' + "ü" * 17 + '"\nWIFI_PASSWORD=""\n',
    "bookmark without URL": 'ADMIN_PASSWORD=Geheim123\nBOOKMARKS="LernSax"\n',
    "bookmark with ftp URL": 'ADMIN_PASSWORD=Geheim123\nBOOKMARKS="Files|ftp://example.org"\n',
    "WIFI_HIDDEN=maybe": GOOD + "WIFI_HIDDEN=maybe\r\n",
}
GOOD_FOR_BOTH = {
    "quoted values with spaces and #": GOOD,
    "open network, hidden": 'ADMIN_PASSWORD=Geheim123\nWIFI_SSID=Schule\nWIFI_PASSWORD=""\nWIFI_HIDDEN=yes\n',
    "WALLPAPER=default and bookmarks": 'ADMIN_PASSWORD=Geheim123\nWALLPAPER=default\n'
                                       'BOOKMARKS="LernSax|https://www.lernsax.de;Plan|http://example.org/plan"\n',
    "cable only": "﻿ADMIN_PASSWORD=Geheim123\r\n",
}


def test_env():
    device = device_check_module()
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "goldfish.env")
        for name, text in BAD_FOR_BOTH.items():
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            installer_ok, message = installer_check(path)
            device_ok, _ = device_accepts(device, path)
            check(not installer_ok and not device_ok,
                  f"env: installer and device both refuse {name} (installer: {message})")
        for name, text in GOOD_FOR_BOTH.items():
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            installer_ok, message = installer_check(path)
            device_ok, device_message = device_accepts(device, path)
            check(installer_ok and device_ok,
                  f"env: installer and device both accept {name} {message}{device_message}")

        # Only the installer: the example password, UTF-16, values cut at " #".
        cases = {
            "the example password change-me": ('ADMIN_PASSWORD="change-me"\n'.encode(), "example value"),
            "a file saved as UTF-16": ("ADMIN_PASSWORD=Geheim123\r\n".encode("utf-16"), "UTF-16"),
            "an unquoted value cut at \" #\"": (b"ADMIN_PASSWORD=abc #123\n", "ADMIN_PASSWORD contains"),
        }
        for name, (data, expected) in cases.items():
            with open(path, "wb") as f:
                f.write(data)
            installer_ok, message = installer_check(path)
            check(not installer_ok and expected in message, f"env: the installer refuses {name} ({message})")

        # ROOM and NUMBER: the installer's answers replace those in the file.
        with open(path, "w", encoding="utf-8") as f:
            f.write('ADMIN_PASSWORD=Geheim123\nROOM="R 2.04"\n')
        check(installer_check(path)[0], "env: check ignores a bad ROOM in the stick's file")
        with open(path, "a", encoding="utf-8") as f:
            f.write('\nROOM="vr1"\nNUMBER="03"\n')
        check(installer_check(path, final=True)[0], "env: check-final accepts the installer's ROOM and NUMBER")
        with open(path, "a", encoding="utf-8") as f:
            f.write('\nNUMBER="0-3"\n')
        check(not installer_check(path, final=True)[0], "env: check-final refuses a bad NUMBER")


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
    test_env()
    test_inventory()
    test_netstick_menu()
    print("All installer logic tests passed.")
