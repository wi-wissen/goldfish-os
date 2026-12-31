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
from datetime import datetime, timezone

ICON_NAME = "goldfish-os"
SCHOOL_ENV = "/usr/share/goldfish/school.env"
# Version 1 of the device settings; converted once by goldfish-apply-setup
# --boot to /etc/goldfish/config/ (goldfish_config.py).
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


# --- Sources and apps that could not be reached or installed -----------------
#
# goldfish-apps, Device Info and the installer describe a problem the same
# way. A problem is a dict, stored by goldfish-apps in apps-state.json
# ("failed"):
#   {"kind": "source", "source": name, "role": "image" or "apps",
#    "host": the host that failed, "result": "certificate", "dns",
#    "unreachable" or "http", "status": HTTP status, "hosts": all hosts of
#    the source, "apps": [{"C": name, "de": name}, ...] the apps it affects}
#   {"kind": "app", "id": app ID, "title": {"C": name, ...},
#    "reason": "not-found", "disk" or "error", "error": text}
#   {"kind": "offline", "apps": [...]}
# The source is named by the build (build/required-hosts.py) from config/:
# Flathub, the image registry, or the host of a .flatpakref.

APPS_STATE = "/var/lib/goldfish/apps-state.json"


def missing_apps():
    """The problems of goldfish-apps' last attempt (see above); [] if all
    apps are installed."""
    try:
        with open(APPS_STATE, encoding="utf-8") as f:
            failed = json.load(f).get("failed", [])
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        return []
    return [p for p in failed if isinstance(p, dict)] if isinstance(failed, list) else []


def title_text(titles, german_text, fallback="?"):
    """The name of an app in German or in the default language."""
    titles = titles or {}
    return (german_text and titles.get("de")) or titles.get("C") or fallback


def host_problem_text(result, host, status, german_text):
    """What went wrong with one host."""
    texts = {
        "certificate": (f"the certificate of {host} was rejected (probably a web filter inspects "
                        "the encrypted connections)",
                        f"das Zertifikat von {host} wurde abgelehnt (vermutlich prüft ein Webfilter "
                        "die verschlüsselten Verbindungen)"),
        "dns": (f"{host} was not found (DNS)", f"{host} wurde nicht gefunden (DNS)"),
        "unreachable": (f"no connection to {host}", f"keine Verbindung zu {host}"),
        "http": (f"{host} answers with error {status or '?'} (perhaps a block page of a web filter)",
                 f"{host} antwortet mit Fehler {status or '?'} (vielleicht eine Sperrseite eines Webfilters)"),
    }
    english, german_version = texts.get(result, (f"{host}: {result}", f"{host}: {result}"))
    return german_version if german_text else english


def problem_text(problem, german_text):
    """One sentence group per problem, the same in the installer, the
    notification and Device Info."""
    if problem.get("kind") == "source":
        what = host_problem_text(problem.get("result"), problem.get("host", "?"),
                                 problem.get("status"), german_text)
        hosts = ", ".join(problem.get("hosts") or [problem.get("host", "?")])
        names = [title_text(t, german_text) for t in problem.get("apps") or []]
        apps = ", ".join(names)
        if len(names) > 5:
            more = len(names) - 4
            apps = ", ".join(names[:4]) + (f" und {more} weitere" if german_text else f" and {more} more")
        source = problem.get("source", "?")
        if problem.get("role") == "image":
            return (f"Die Quelle {source} des Systems (Installation und Updates) ist nicht erreichbar: {what}. "
                    f"Der Webfilter der Schule muss {hosts} durchlassen."
                    if german_text else
                    f"The source {source} of the system (installation and updates) cannot be reached: {what}. "
                    f"The school's web filter must let {hosts} through.")
        return (f"Die Quelle {source} ist nicht erreichbar: {what}. Betroffene Apps: {apps}. "
                f"Der Webfilter der Schule muss {hosts} durchlassen."
                if german_text else
                f"The source {source} cannot be reached: {what}. Affected apps: {apps}. "
                f"The school's web filter must let {hosts} through.")
    if problem.get("kind") == "offline":
        apps = ", ".join(title_text(t, german_text) for t in problem.get("apps") or [])
        return (f"Das Gerät ist offline. Diese Apps folgen, sobald es online ist: {apps}."
                if german_text else
                f"The device is offline. These apps follow as soon as it is online: {apps}.")
    name = title_text(problem.get("title"), german_text, problem.get("id", "?").rsplit(".", 1)[-1])
    english, german_version = {
        "not-found": ("was not found at its source.", "wurde an ihrer Quelle nicht gefunden."),
        "disk": ("could not be installed: the disk is full.",
                 "konnte nicht installiert werden: Die Festplatte ist voll."),
        "offline": ("could not be installed: the device is offline.",
                    "konnte nicht installiert werden: Das Gerät ist offline."),
    }.get(problem.get("reason"), ("could not be installed (details: journalctl -u goldfish-apps).",
                                  "konnte nicht installiert werden (Details: journalctl -u goldfish-apps)."))
    return f"{name} {german_version if german_text else english}"


def problem_details(problem, german_text):
    """The same problem as problem_text, laid out for Device Info: what is
    missing, why, and the addresses the school's web filter must let
    through as a list. Several lines."""
    def t(english, german_version):
        return german_version if german_text else english
    names = [title_text(x, german_text) for x in problem.get("apps") or []]
    kind = problem.get("kind")
    if kind == "source":
        if problem.get("role") == "image":
            missing = t("installation and updates of the system", "Installation und Updates des Systems")
        else:
            missing = ", ".join(names) or "?"
        # Only the hosts that failed (older states: the first failed host).
        failed = problem.get("failed") or [{"host": problem.get("host", "?"), "result": problem.get("result"),
                                            "status": problem.get("status")}]
        # Every address the source needs, each once, with the source and
        # what it delivers, so that it is clear why each one is named.
        hosts = list(dict.fromkeys(problem.get("hosts") or [f["host"] for f in failed]))
        source = problem.get("source", "?")
        if problem.get("role") == "image":
            purpose = t("system", "System")
        else:
            purpose = t("for ", "für ") + (", ".join(names) or "?")
        reasons = []
        for result in dict.fromkeys(f["result"] for f in failed):
            group = ", ".join(f["host"] for f in failed if f["result"] == result)
            status = next((f.get("status") for f in failed if f["result"] == result), None) or "?"
            reasons.append({
                "certificate": t(f"The web filter rejects the certificate of {group}.",
                                 f"Der Webfilter lehnt das Zertifikat von {group} ab."),
                "dns": t(f"{group} is not found (DNS).", f"{group} wird nicht gefunden (DNS)."),
                "unreachable": t(f"No connection to {group}.", f"Keine Verbindung zu {group}."),
                "http": t(f"{group} answers with error {status} (perhaps a block page of the web filter).",
                          f"{group} antwortet mit Fehler {status} (vielleicht eine Sperrseite des Webfilters)."),
            }.get(result, f"{group}: {result}."))
        return "\n".join([t("Missing: ", "Fehlt: ") + missing, t("Why: ", "Grund: ") + " ".join(reasons),
                          t("To allow: ", "Freizugeben: ") + f"{source} ({purpose}): " + ", ".join(hosts)])
    if kind == "offline":
        return "\n".join([t("Missing: ", "Fehlt: ") + (", ".join(names) or "?"),
                          t("Why: the device is offline. The apps follow as soon as it is online.",
                            "Grund: Das Gerät ist offline. Die Apps folgen, sobald es online ist.")])
    name = title_text(problem.get("title"), german_text, problem.get("id", "?").rsplit(".", 1)[-1])
    why = {
        "not-found": t("it was not found at its source.", "Sie wurde an ihrer Quelle nicht gefunden."),
        "disk": t("the disk is full.", "Die Festplatte ist voll."),
        "offline": t("the device is offline.", "Das Gerät ist offline."),
    }.get(problem.get("reason"), t("the installation failed; it is tried again automatically.",
                                   "Die Installation ist fehlgeschlagen; sie wird automatisch wiederholt."))
    return "\n".join([t("Missing: ", "Fehlt: ") + name, t("Why: ", "Grund: ") + why])


def apps_update_failure_text():
    """Why the last app update failed, in plain words: the problems of the
    apps that could not be installed (problem_details), or else the reason
    goldfish-apps recorded for "flatpak update"."""
    problems = missing_apps()
    if problems:
        return "\n\n".join(problem_details(p, german()) for p in problems)
    try:
        with open(APPS_STATE, encoding="utf-8") as f:
            reason = (json.load(f).get("update_failed") or {}).get("reason", "")
    except (OSError, ValueError, AttributeError):
        reason = ""
    return {
        "offline": tr("The device is offline. The update is tried again later.",
                      "Das Gerät ist offline. Das Update wird später wiederholt."),
        "disk": tr("The disk is full.", "Die Festplatte ist voll."),
    }.get(reason, tr("An app could not be updated. The update is tried again automatically.",
                     "Eine App konnte nicht aktualisiert werden. Das Update wird automatisch wiederholt."))


# What the containers library says about an image without a valid signature
# (build/image-signing.py).
SIGNATURE_ERROR = re.compile(r"signature was required|signature verification failed|is not accepted|rejected by policy")


# goldfish-update's own words about a version it refused.
VERSION_ERROR = re.compile(r"The image source offers version (\S+?),? (?:which is older than (\S+?)|under the name (\S+?))\. ")


def update_error(text):
    """The error of an update check as Device Info shows it."""
    match = VERSION_ERROR.search(text or "")
    if match and match.group(2):
        return tr("The image source offers the older version {}. It was not installed; this device keeps its version.",
                  "Die Quelle des Systems bietet die ältere Version {} an. Sie wurde nicht installiert, "
                  "dieses Gerät behält seine Version.").format(match.group(1))
    if match:
        return tr("The image source offers version {} instead of {}. It was not installed.",
                  "Die Quelle des Systems bietet Version {} statt {} an. Sie wurde nicht installiert."
                  ).format(match.group(1), match.group(3))
    if SIGNATURE_ERROR.search(text or ""):
        return tr("The image has no valid signature and was not installed. This device keeps its version.",
                  "Das Image hat keine gültige Signatur und wurde nicht installiert. Dieses Gerät behält seine Version.")
    return text


# From this age on Device Info warns that the system is old.
OLD_SYSTEM_DAYS = 60


def system_age_days(build_date, now=None):
    """How many days ago the running image was built; None if unknown (a
    local build) or in the future (a wrong clock)."""
    try:
        built = datetime.fromisoformat(build_date.replace("Z", "+00:00"))
        now = now or datetime.now(timezone.utc)
        days = (now - built).days
    except (ValueError, TypeError, AttributeError):
        return None
    return days if days >= 0 else None


def device_info():
    """Everything Device Info shows, as a dict (also printed by --json)."""
    os_release = read_env_file("/usr/lib/os-release")
    school = read_env_file(SCHOOL_ENV)
    state = read_update_state()
    version = os_release.get("GOLDFISH_VERSION", "")
    # A version that is already running is never pending: the state of a
    # check before the restart into it (feedback 5), or a device installed
    # from the stick that follows its local image and finds the same version
    # in the registry (feedback 3).
    available = bool(state.get("update_available", False))
    available_version = state.get("available_version", "")
    if available and not state.get("update_staged") and available_version and available_version == version:
        available, available_version = False, ""
    if available and not available_version and state.get("boot_id") != current_boot_id():
        # An unknown version found before the last restart: unclear whether it
        # is the running one; the check after boot answers again.
        available = False
    return {
        "missing_apps": missing_apps(),
        "device_name": socket.gethostname(),
        "os_name": school.get("OS_NAME", os_release.get("NAME", "")),
        "version": version,
        "build_date": os_release.get("GOLDFISH_BUILD_DATE", ""),
        "git_commit": os_release.get("GOLDFISH_GIT_COMMIT", ""),
        "image": state.get("image") or school.get("IMAGE", "") + ":latest",
        "last_check": state.get("last_check", ""),
        "last_check_result": state.get("result", ""),
        "last_check_error": update_error(state.get("error", "")),
        "update_staged": bool(state.get("update_staged", False)),
        "staged_version": state.get("staged_version", ""),
        # A newer image exists but is not downloaded yet (found by the check
        # after boot; the download follows after a random delay).
        "update_available": available,
        "available_version": available_version,
        "age_days": system_age_days(os_release.get("GOLDFISH_BUILD_DATE", "")),
    }


# --- "Check for updates now" (Device Info) ------------------------------------

CHECK_NOW_SOCKET = "/run/goldfish/check-now.sock"


def request_check():
    """Ask for "Check for updates now" through goldfish-check-now.socket and
    wait for the answer: one line of JSON when the check has finished (or at
    once, if a check ended less than five minutes ago). Returns (result dict,
    error text)."""
    data = b""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(CHECK_NOW_SOCKET)
            while True:
                chunk = connection.recv(4096)
                if not chunk:
                    break
                data += chunk
    except OSError as error:
        return {}, str(error)
    try:
        return json.loads(data.decode("utf-8").strip().splitlines()[-1]), ""
    except (IndexError, UnicodeDecodeError, json.JSONDecodeError):
        return {}, "no answer from goldfish-check-now.socket (journalctl -u 'goldfish-check-now@*')"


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
    """Run "Check for updates now" (goldfish-check-now.socket) and wait for
    it. Returns {"image": (state, title, detail), "apps": (state, title,
    detail)}; image states: staged, none, failed, cooldown; app states:
    updated, none, failed, cooldown."""
    before = installed_flatpaks()
    result, error_text = request_check()
    after = installed_flatpaks()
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

    if result.get("refused") or not result.get("image"):
        # The check could not be asked for, or was refused.
        if result.get("refused"):
            error_text = tr("This account may not start the check.", "Dieses Konto darf die Suche nicht starten.")
        failed = ("failed", tr("The check could not be started", "Die Suche konnte nicht gestartet werden"),
                  error_text)
        return {"image": failed, "apps": failed}

    if result.get("image") != "ok":
        image = ("failed", tr("System: the check failed", "System: Die Prüfung ist fehlgeschlagen"),
                 info["last_check_error"] or tr("The image source could not be reached. It is tried again later.",
                                                "Die Quelle des Systems war nicht erreichbar. Es wird später erneut versucht."))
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
                apps_update_failure_text())
    elif changed:
        apps = ("updated", tr("Apps: {} updated", "Apps: {} aktualisiert").format(len(changed)),
                tr("Open apps use the new version when they are started again. ({})",
                   "Geöffnete Apps nutzen die neue Version, wenn sie neu gestartet werden. ({})")
                .format(", ".join(ref.split("/")[1] for ref in changed)))
    else:
        apps = ("none", tr("Apps: all up to date", "Apps: Alle sind aktuell"),
                tr("No app needed an update.", "Keine App brauchte ein Update."))
    return {"image": image, "apps": apps}
