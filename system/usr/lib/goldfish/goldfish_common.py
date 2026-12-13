"""Shared helpers for the small Goldfish OS tools (Device Info, Update now,
Device setup): texts in English and German, and the device information.

The tools run with the system Python and the GTK 4 / libadwaita bindings that
are part of Fedora Silverblue; nothing else is needed.
"""

import json
import os
import re
import socket
import subprocess
from datetime import datetime

ICON_NAME = "goldfish-os"
SCHOOL_ENV = "/usr/share/goldfish/school.env"
DEVICE_ENV = "/etc/goldfish/device.env"
UPDATE_STATE = "/var/lib/goldfish/update-state.json"


def parse_env_text(text):
    """Parse KEY=value lines (the format of school.env and goldfish.env).

    The text is parsed, never run as shell code. The rules are the same as in
    the shell helper /usr/libexec/goldfish/env-value, which documents them;
    build/check-env-parsers.py checks that both agree. In short: lines end
    with a line feed (a carriage return before it is ignored), spaces are
    space and tab (a no-break space counts as one), quoted values end at the
    last quote of the same kind, unquoted values end before " #", the last
    line of a key counts. Returns a dict.
    """
    values = {}
    if text.startswith("\ufeff"):  # byte order mark
        text = text[1:]
    text = text.replace("\u00a0", " ")  # no-break space
    for line in text.split("\n"):
        if line.endswith("\r"):  # Windows line end
            line = line[:-1]
        line = line.strip(" \t")
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)[ \t]*=(.*)$", line, re.DOTALL)
        if not match:  # also comments: they start with "#"
            continue
        key, raw = match.group(1), match.group(2).lstrip(" \t")
        quote, rest = raw[:1], raw[1:]
        if quote in ("\"", "'") and quote in rest:
            value = rest[:rest.rindex(quote)]
        else:
            value = re.split(r"[ \t]#", raw, maxsplit=1)[0].rstrip(" \t")
        values[key] = value
    return values


def read_text_file(path):
    """Read a text file that may have been edited on Windows: UTF-8 with or
    without byte order mark, or else the Windows code page 1252 (whose five
    unused bytes are dropped, as env-value does)."""
    with open(path, "rb") as f:
        data = f.read()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="ignore")


def read_env_file(path):
    """Read a KEY=value file with parse_env_text; a missing file gives {}."""
    try:
        return parse_env_text(read_text_file(path))
    except FileNotFoundError:
        return {}


def german():
    """True if the user's language is German. The session language follows
    the system language unless the user changed it."""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var)
        if value:
            return value.split(":")[0].startswith("de")
    return False


def tr(english, german_text):
    """Return the text in the user's language (German or English)."""
    return german_text if german() else english


def format_time(iso_text):
    """Turn an ISO 8601 time into local time, for example 2026-12-12 14:05."""
    if not iso_text:
        return ""
    try:
        moment = datetime.fromisoformat(iso_text.replace("Z", "+00:00"))
    except ValueError:
        return iso_text
    return moment.astimezone().strftime("%Y-%m-%d %H:%M")


def current_boot_id():
    with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as f:
        return f.read().strip()


def read_update_state():
    """The result of the last update check, written by goldfish-update."""
    try:
        with open(UPDATE_STATE, encoding="utf-8") as f:
            state = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    # A staged update becomes the running version at the next restart (or is
    # dropped if the device was switched off without shutting down). So the
    # staged information only counts during the boot in which it was written.
    if state.get("boot_id") != current_boot_id():
        state["update_staged"] = False
        state["staged_version"] = ""
    return state


def device_info():
    """Everything Device Info shows, as a dict (also printed by --json)."""
    os_release = read_env_file("/usr/lib/os-release")
    school = read_env_file(SCHOOL_ENV)
    state = read_update_state()
    return {
        "device_name": socket.gethostname(),
        "os_name": school.get("OS_NAME", os_release.get("NAME", "")),
        "version": os_release.get("GOLDFISH_VERSION", ""),
        "build_date": os_release.get("GOLDFISH_BUILD_DATE", ""),
        "git_commit": os_release.get("GOLDFISH_GIT_COMMIT", ""),
        "image": state.get("image") or school.get("IMAGE", "") + ":latest",
        "last_check": state.get("last_check", ""),
        "last_check_result": state.get("result", ""),
        "last_check_error": state.get("error", ""),
        "update_staged": bool(state.get("update_staged", False)),
        "staged_version": state.get("staged_version", ""),
        # A newer image exists but is not downloaded yet (found by the check
        # after boot; the download follows after a random delay).
        "update_available": bool(state.get("update_available", False)),
        "available_version": state.get("available_version", ""),
    }


# --- "Check for updates now" (Device Info) ------------------------------------

CHECK_NOW_UNIT = "goldfish-check-now.service"
CHECK_NOW_RESULT = "/run/goldfish/check-now.json"


def start_unit(unit):
    """Start a system service and wait until it has finished; returns
    (success, error text). A polkit rule (10-goldfish.rules) lets both
    accounts start goldfish-check-now.service without a password; if that
    rule were missing, --no-ask-password makes this fail at once instead of
    asking. A start while the service is running joins that run."""
    process = subprocess.run(["systemctl", "start", "--no-ask-password", unit],
                             capture_output=True, text=True)
    return process.returncode == 0, process.stderr.strip()


def installed_flatpaks():
    """{ref: commit} of the system-wide Flatpak apps and runtimes."""
    process = subprocess.run(["flatpak", "list", "--system", "--columns=ref,active"],
                             capture_output=True, text=True)
    refs = {}
    for line in process.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            refs[parts[0]] = parts[1]
    return refs


def check_now():
    """Run "Check for updates now" (goldfish-check-now.service) and wait for
    it. Returns {"image": (state, title, detail), "apps": (state, title,
    detail)}; image states: staged, none, failed, cooldown; app states:
    updated, none, failed, cooldown."""
    before = installed_flatpaks()
    success, error_text = start_unit(CHECK_NOW_UNIT)
    after = installed_flatpaks()
    try:
        with open(CHECK_NOW_RESULT, encoding="utf-8") as f:
            result = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        result = {}
    info = device_info()

    if result.get("cooldown"):
        minutes = max(1, (int(result.get("retry_after", 60)) + 59) // 60)
        wait = tr("Checked a moment ago; you can check again in {} min.",
                  "Gerade erst geprüft; eine neue Suche ist in {} Min. möglich.").format(minutes)
        if info["update_staged"]:
            image = ("cooldown", tr("System: update ready – please restart",
                                    "System: Update bereit – bitte neu starten"), wait)
        else:
            image = ("cooldown", tr("System: checked a moment ago",
                                    "System: Gerade erst geprüft"), wait)
        return {"image": image,
                "apps": ("cooldown", tr("Apps: checked a moment ago", "Apps: Gerade erst geprüft"), wait)}

    if not success and not result.get("image"):
        # The unit could not be started at all (for example no permission).
        failed = ("failed", tr("The check could not be started", "Die Suche konnte nicht gestartet werden"),
                  error_text)
        return {"image": failed, "apps": failed}

    if result.get("image") != "ok":
        image = ("failed", tr("System: the check failed", "System: Die Prüfung ist fehlgeschlagen"),
                 info["last_check_error"] or "journalctl -u goldfish-update")
    elif info["update_staged"]:
        image = ("staged", tr("System: update ready – please restart",
                              "System: Update bereit – bitte neu starten"),
                 tr("Version {} has been downloaded and becomes active at the next restart.",
                    "Version {} ist heruntergeladen und wird beim nächsten Neustart aktiv.")
                 .format(info["staged_version"]))
    else:
        image = ("none", tr("System: no update available", "System: Kein Update verfügbar"),
                 tr("Version {} is the newest.", "Version {} ist die neueste.").format(info["version"]))

    changed = sorted(ref for ref, commit in after.items() if before.get(ref) not in (None, commit))
    if result.get("apps") != "ok":
        apps = ("failed", tr("Apps: the update failed", "Apps: Die Aktualisierung ist fehlgeschlagen"),
                "journalctl -u goldfish-apps-update")
    elif changed:
        apps = ("updated", tr("Apps: {} updated", "Apps: {} aktualisiert").format(len(changed)),
                tr("Open apps use the new version when they are started again. ({})",
                   "Geöffnete Apps nutzen die neue Version, wenn sie neu gestartet werden. ({})")
                .format(", ".join(ref.split("/")[1] for ref in changed)))
    else:
        apps = ("none", tr("Apps: all up to date", "Apps: Alle sind aktuell"),
                tr("No app needed an update.", "Keine App brauchte ein Update."))
    return {"image": image, "apps": apps}
