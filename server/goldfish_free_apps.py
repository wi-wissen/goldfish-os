"""The search for free apps on the page "Tablets".

F-Droid's own index has 80 MB. Guppy's website makes a small list out of it,
at every build and once a week (scripts/fdroid_apps.py there), and this page
uses the same one:

    {"version": 1, "time": SECONDS, "apps": [[package, signer, English name,
     German name, English text, German text, notes], ...]}

It is loaded by the app, not by the root helper, and only when somebody
searches; the words typed stay here. The signer is written into
android.json, so a tablet installs nothing else under that name.
"""

import json
import re
import unicodedata

import goldfish_android as ga
import goldfish_android_cache as cache

LIMIT = 10 * 2 ** 20
NOTES = {"a": "Zeigt Werbung.", "t": "Gibt Daten über die Person weiter.",
         "n": "Braucht einen Dienst im Internet, der nicht frei ist.", "o": "Läuft nicht auf Android 11."}


def address():
    """Next to Guppy's updates."""
    return cache.guppy_updates().rsplit("/", 1)[0] + "/apps/fdroid.json"


def plain(text):
    """"Übung" and "ubung" are the same for a search."""
    return "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch)).lower()


class FreeApps:
    """The list; "search" gives {"package", "signer", "name", "text", "notes"}."""

    def __init__(self, raw):
        """Raises ValueError."""
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("version") != 1 or not isinstance(data.get("apps"), list):
            raise ValueError("not the list of free apps")
        self.entries = []
        for line in data["apps"]:
            if not isinstance(line, list) or len(line) < 7 or not all(isinstance(part, str) for part in line):
                continue
            package, signer, english, german, text, german_text, notes = line[:7]
            if len(package) > ga.PACKAGE_MAX or not ga.PACKAGE.fullmatch(package) or not re.fullmatch("[0-9a-f]{64}", signer):
                continue
            app = {"package": package, "signer": signer, "name": german or english, "text": german_text or text,
                   "notes": [NOTES[note] for note in notes if note in NOTES]}
            self.entries.append((plain(app["name"]), plain(" ".join((english, german, text, german_text, package))), app))

    def search(self, text, most=30):
        """Every word must be somewhere. Names count more than texts, the
        beginning of a name the most, as on Guppy's website."""
        wanted = " ".join(plain(text).split())
        if len(wanted) < 2:
            return []
        words, found = wanted.split(), []

        def rank(name, everything):
            if name == wanted:
                return 0
            if name.startswith(wanted):
                return 1
            if " " + wanted in " " + name:
                return 2
            if all(word in name for word in words):
                return 3
            return 4 if all(" " + word in " " + everything for word in words) else 5
        for name, everything, app in self.entries:
            if all(word in everything for word in words):
                found.append((rank(name, everything), len(name), len(found), app))
        # "malen" is also inside of "minimalen": that only helps when there is nothing better.
        better = [it for it in found if it[0] < 5] or found
        return [it[3] for it in sorted(better, key=lambda it: it[:3])[:most]]


def load():
    """Raises OSError or ValueError."""
    with cache.open_url(address(), {}) as answer:
        raw = answer.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("too large")
    return FreeApps(raw)
