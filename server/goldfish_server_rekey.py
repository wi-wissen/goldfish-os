"""After a device was lost: the school's secrets it knew, to be set anew
(docs/SPEC.md, "Removing a device"). The one place for these steps: what
they are, their texts, how the school server tells that one is done.

The app Schulserver removes the device (goldfish_server_accounts
.AccountService.remove_device) and then shows STEPS. Its root helper
(goldfish-server-admin) remembers in /var/lib/goldfish-server/removed.json
(root only) which devices were removed and a salted hash of each secret as
it was then; a step is done once the secret of this server is another one.
Nothing here changes a secret: Device setup does, as always, and the paired
devices fetch the new ones with the settings.

    {"devices": [{"id", "name", "removed"}],   removed devices (a restore of
                                               an older backup leaves them out)
     "salt": hex, "since": time, "before": {step: hash or null}}
                                               only while steps are shown
"""

import hmac
import json
import os
import secrets
from datetime import datetime, timezone

import goldfish_config as config
import goldfish_school_key as school_key
import goldfish_server as gs

REMOVED = gs.STATE_DIR + "/removed.json"

# (id, page of Device setup, title, what to do), texts in English and German.
# In this order: who has the pairing key or the main password could
# otherwise pair another device and fetch what is set after them.
STEPS = (
    ("pairing", "stick",
     ("Pairing key", "Verbindungsschlüssel"),
     ("Make a new server.json with the configuration editor on goldfish-os.de, put it on the stick and apply it "
      "here. Devices already paired stay paired.",
      "Mit dem Konfigurationseditor auf goldfish-os.de eine neue server.json erzeugen, auf den Stick kopieren und "
      "hier übernehmen. Schon verbundene Geräte bleiben verbunden.")),
    ("main", "device",
     ("Main password", "Hauptpasswort"),
     ("Set a new one here and in the admin.json on the stick.",
      "Hier neu setzen, ebenso in der admin.json auf dem Stick.")),
    ("admin", "device",
     ("Admin password", "Admin-Passwort"),
     ("Set a new one here and in the admin.json on the stick.",
      "Hier neu setzen, ebenso in der admin.json auf dem Stick.")),
    ("classroom", "stick",
     ("School key", "Schulschlüssel"),
     ("Make a new classroom.json with the editor, put it on the stick and apply it here. Klassenraum reaches a "
      "device again once it has fetched the new key. On each teacher PC open Klassenraum once with the admin "
      "password.",
      "Mit dem Editor eine neue classroom.json erzeugen, auf den Stick kopieren und hier übernehmen. Klassenraum "
      "erreicht ein Gerät wieder, sobald es den neuen Schlüssel geholt hat. Auf jedem Lehrerrechner Klassenraum "
      "einmal mit dem Admin-Passwort öffnen.")),
    ("wifi", "network",
     ("Wi-Fi password", "WLAN-Passwort"),
     ("Last: set the new one here and wait until the devices have fetched it, then change it in the access points. "
      "In between the devices have no Wi-Fi.",
      "Zuletzt: hier eintragen, warten, bis die Geräte es geholt haben, dann in den Access Points ändern. "
      "Dazwischen haben die Geräte kein WLAN.")),
)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def secrets_now():
    """{step id: the secret of this server now, or None if there is none}.
    The school key as its public part: that says which key it is, however
    the private one is stored."""
    files, _wallpaper = gs.school_settings(config, ("admin", "network", "classroom"))
    classroom = files.get("classroom")
    return {"pairing": (config.load_applied("server") or {}).get("key"),
            "main": (files.get("admin") or {}).get("root_hash"),
            "admin": (files.get("admin") or {}).get("password_hash"),
            "classroom": school_key.state_of(classroom)["public"] if classroom else None,
            "wifi": ((files.get("network") or {}).get("wifi") or {}).get("password") or None}


def digests(salt):
    return {step: hmac.new(bytes.fromhex(salt), value.encode(), "sha256").hexdigest() if value else None
            for step, value in secrets_now().items()}


def load():
    try:
        with open(REMOVED, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict) or not isinstance(data.get("devices"), list):
        return {"devices": []}
    return data


def save(data):
    os.makedirs(os.path.dirname(REMOVED), mode=0o755, exist_ok=True)
    config.write_file(REMOVED, data, 0o600)


def removed(device_id, name, lost):
    """The device was removed; LOST: the steps begin (anew: another lost
    device may know what was set since the last one)."""
    data = load()
    data["devices"] = [d for d in data["devices"] if d.get("id") != device_id]
    data["devices"].append({"id": device_id, "name": name, "removed": now(), "lost": bool(lost)})
    if lost:
        data["salt"] = secrets.token_hex(16)
        data["since"] = data.get("since") or now()
        data["before"] = digests(data["salt"])
    save(data)


def state():
    """For the app: {"active", "devices": [names], "distribute", "steps":
    [{"id", "done"}]}; without a secret of a step, the step is left out."""
    data = load()
    if not isinstance(data.get("before"), dict):
        return {"active": False, "devices": [], "steps": [], "distribute": gs.distributing()}
    current = digests(data["salt"])
    return {"active": True, "distribute": gs.distributing(),
            "devices": [d.get("name", "") for d in data["devices"] if d.get("lost")
                        and d.get("removed", "") >= data.get("since", "")],
            "steps": [{"id": step[0], "done": current.get(step[0]) != data["before"].get(step[0])}
                      for step in STEPS if data["before"].get(step[0])]}


def finish():
    """The steps are done, or no longer wanted."""
    data = load()
    for key in ("salt", "since", "before"):
        data.pop(key, None)
    save(data)


def without_removed(devices):
    """The device list of a backup (devices.json) without the devices
    removed here after they were paired: a restore must not bring their
    access back."""
    gone = {d.get("id"): d.get("removed", "") for d in load()["devices"]}
    return {key: entry for key, entry in devices.items()
            if not (key in gone and str((entry if isinstance(entry, dict) else {}).get("paired", "")) <= gone[key])}
