#!/usr/bin/python3
"""TEST ONLY (container-test.sh; needs only Python): what a device offers
("platform", "features") and the commands "reset" and "kiosk" for tablets
with Android, in goldfish_classroom.py and through the allow list of the root
helper goldfish-classroom-link. Prints PASS or FAIL lines; exits 1 if a check
failed."""

import importlib.machinery
import importlib.util
import json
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
check([gc.kiosk_name(v) for v in (" Klassen\u202earbeit\n", "x" * 50, "\u200b", 5, None)] == ["Klassenarbeit", "x" * 40, "", "", ""],
      "the name of a set has 40 visible characters at most")
check(gc.kiosk_addresses(["https://anton.app/a?b=1", "https://anton.app/a?b=1", "HTTP://r204.example:8080", "https://a:b@evil.example/",
                          "file:///sdcard/x", "javascript:alert(1)", "https://a.example/ x", "https://a.example\\@b", "https://", 5,
                          "https://a.example/" + "x" * 300]) == ["https://anton.app/a?b=1", "HTTP://r204.example:8080"],
      "only addresses of websites, without a user name, each once")
check(gc.kiosk_offers({"home": True, "sets": ["Klassenarbeit", " Klassenarbeit ", "", 5, "Rechnen"],
                       "pages": [{"address": "https://anton.app", "name": "ANTON"}, {"address": "https://b.example"}, {"name": "x"}, 7]})
      == {"home": True, "sets": ["Klassenarbeit", "Rechnen"], "pages": {"https://anton.app": "ANTON", "https://b.example": "https://b.example"}},
      "what a tablet can be restricted to")
nothing = {"home": False, "sets": [], "pages": {}}
check(all(gc.kiosk_offers(v) == nothing for v in (None, [], "x", {"home": 1, "sets": "abc", "pages": {}})), "a tablet that does not say it offers none of it")
check(len(gc.kiosk_offers({"sets": [f"s{i}" for i in range(999)]})["sets"]) == 100, "at most 100 sets")
full = {"type": "state", "kiosk": [f"{'a' * 40}.b{i}" for i in range(60)], "kiosk_addresses": [f"https://{i}/{'x' * 280}" for i in range(40)],
        "kiosk_apps": [{"package": f"{'a' * 40}.b{i}", "name": "\u00e4" * 40} for i in range(60)],
        "kiosk_offers": {"home": True, "sets": ["\u00e4" * 40] * 100, "pages": [{"address": f"https://{i}/{'x' * 280}", "name": "\u00e4" * 40} for i in range(40)]}}
size = len(json.dumps(full, ensure_ascii=False).encode())   # as the tablets write it
check(size < gc.MAX_HEADER, f"all of it fits into one message ({size} bytes)")

# --- A device that keeps its blocks over a restart -------------------------------------

check(gc.KEEPS in gc.features({"features": ["lock", "keeps"]}) and gc.KEEPS not in gc.features({}), "only a device that says so keeps its blocks")
check(gc.changed({"internet": 312, "kiosk": 0.5, "locked": True, "media": -1, "drives": "5", "x": 1, "storage": 1e99}) == {"internet": 312, "kiosk": 0.5}
      and gc.changed(None) == gc.changed([1]) == {}, "only seconds count")
check(gc.missed_wish([(False, 100)], True, 500) is False, "switched off here while the device was off: it is told")
check(gc.missed_wish([(False, 100)], True, 30) is None, "switched on by somebody else after that: it stays")
check(gc.missed_wish([(True, 100)], False, 30) is None, "lifted by somebody else after that: it is not put back")
check(gc.missed_wish([(True, 100)], False, 500) is True and gc.missed_wish([(True, 100)], False, None) is True,
      "switched on here for a device that comes later")
check(gc.missed_wish([], True, None) is None and gc.missed_wish([None], True, 5) is None, "without a wish the device keeps what it has")
check(gc.missed_wish([(True, 200), (False, 100)], True, 500) is False and gc.missed_wish([(False, 200), (True, 100)], True, 500) is None,
      "of the room's switch and the tile's the later one counts")
check(gc.missed_wish([(False, 100)], False, 500) is None and gc.missed_wish([(False, 100)], True, 100) is None, "nothing is sent without need")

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
check(passed_on({"cmd": "kiosk", "home": True, "packages": ["a.b"], "minutes": 45, "evil": 1}) == [{"cmd": "kiosk", "home": True, "minutes": 45}],
      "only the start page")
check(passed_on({"cmd": "kiosk", "set": "Klassenarbeit", "minutes": 45}) == [{"cmd": "kiosk", "set": "Klassenarbeit", "minutes": 45}],
      "a set of the school, by its name")
check(passed_on({"cmd": "kiosk", "set": "\n"}) == [] and passed_on({"cmd": "kiosk", "set": 5}) == [], "a broken name is not sent: it would end the kiosk")
check(passed_on({"cmd": "kiosk", "packages": ["a.b"], "addresses": ["https://anton.app", "file:///x"], "minutes": 5})
      == [{"cmd": "kiosk", "packages": ["a.b"], "minutes": 5, "addresses": ["https://anton.app"]}], "websites beside the apps")
check(passed_on({"cmd": "update"}) == [] and passed_on({"cmd": "format"}) == [], "other commands stay refused")
check(passed_on({"cmd": "lock"}) == [{"cmd": "lock"}]
      and passed_on({"cmd": "internet", "on": True}) == [{"cmd": "internet", "on": True}]
      and passed_on({"cmd": "power", "action": "reboot"}) == [{"cmd": "power", "action": "reboot"}],
      "the commands from before are unchanged")

print(f"{len(failed)} failed")
sys.exit(1 if failed else 0)
