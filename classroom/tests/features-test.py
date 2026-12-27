#!/usr/bin/python3
"""TEST ONLY (container-test.sh; needs only Python): what a device offers
("platform", "features") and the commands "reset" and "kiosk" for tablets
with Android, in goldfish_classroom.py and through the allow list of the root
helper goldfish-classroom-link. Prints PASS or FAIL lines; exits 1 if a check
failed."""

import importlib.machinery
import importlib.util
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, ".."))
import goldfish_classroom as gc  # noqa: E402

failed = []


def check(ok, text):
    print(("PASS: " if ok else "FAIL: ") + text, flush=True)
    if not ok:
        failed.append(text)


# --- What a device offers ---------------------------------------------------------------

check(gc.features({}) == set(gc.FEATURES), "a device without a list offers what Goldfish OS offered before the list")
check(gc.features({"features": "lock"}) == set(gc.FEATURES), "a list that is no list counts as none")
check(gc.features({"features": ["lock", "kiosk", "fly", 5, None]}) == {"lock", "kiosk"},
      "only known names of a list count")
check(gc.features({"features": []}) == set(), "an empty list offers nothing")
check(not set(gc.FEATURES) & set(gc.ANDROID_FEATURES), "Goldfish OS does not offer reset and kiosk")
check(gc.kiosk_packages(["org.example.app", "org.example.app", "app", "../x.y", "-a.b", "org.example.app\n", 5, "a" * 300 + ".b"])
      == ["org.example.app"], "only valid app IDs, each once")
check(gc.kiosk_packages("org.example.app") == [] and len(gc.kiosk_packages([f"a.b{i}" for i in range(999)])) == 60,
      "at most 60 of a list, nothing of something else")
check(gc.kiosk_apps([{"package": "a.b", "name": " Mathe\n"}, {"package": "a.c", "name": 5}, {"name": "x"}, 7])
      == {"a.b": "Mathe", "a.c": "a.c"}, "the apps to choose from, with clean names")
check([gc.kiosk_minutes(v) for v in (45, 0, 10 ** 9, "5", None, True)] == [45, 1, 480, 60, 60, 60],
      "the minutes of a kiosk are 1 to 480, else 60")

# --- The root helper --------------------------------------------------------------------

loader = importlib.machinery.SourceFileLoader("link", os.path.join(here, "..", "goldfish-classroom-link"))
link = importlib.util.module_from_spec(importlib.util.spec_from_loader("link", loader))
sys.dont_write_bytecode = True
loader.exec_module(link)


class Connection:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)


device = link.connections["r204-07"] = Connection()


def passed_on(message):
    device.sent.clear()
    link.handle({"cmd": "send", "name": "r204-07", "message": message}, None)
    return device.sent


check(passed_on({"cmd": "reset", "evil": 1}) == [{"cmd": "reset"}], "the helper passes reset on, and nothing with it")
check(passed_on({"cmd": "kiosk", "packages": ["org.example.app", "../x"], "minutes": 45, "evil": 1})
      == [{"cmd": "kiosk", "packages": ["org.example.app"], "minutes": 45}], "the helper passes a kiosk on, checked")
check(passed_on({"cmd": "kiosk"}) == [{"cmd": "kiosk", "packages": [], "minutes": 60}], "a kiosk without apps ends it")
check(passed_on({"cmd": "update"}) == [] and passed_on({"cmd": "format"}) == [], "other commands stay refused")
check(passed_on({"cmd": "lock"}) == [{"cmd": "lock"}]
      and passed_on({"cmd": "internet", "on": True}) == [{"cmd": "internet", "on": True}]
      and passed_on({"cmd": "power", "action": "reboot"}) == [{"cmd": "power", "action": "reboot"}],
      "the commands from before are unchanged")

print(f"{len(failed)} failed")
sys.exit(1 if failed else 0)
