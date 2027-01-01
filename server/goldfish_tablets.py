"""What a tablet with Android (https://github.com/wi-wissen/guppy) reports
about its versions, for the page "Geräte" of the app Schulserver.

On Goldfish OS the apps and the system are one image with one version. On a
tablet they are two: the app Guppy, and Android with its security patches,
each with an update of its own. Beside "image_version": "Guppy 0.3.0" a tablet
adds to its report (POST /v1/report, goldfish_server.inventory()), all of it
optional, "" or missing if it does not know:

    "image_state": "current" | "loading" | "waiting"            of Guppy
    "android_version": "14"
    "android_patch": "2026-11-05"           the security patch level
    "android_state": "current" | "waiting" | "installing"
        "current": nothing has been reported to Android as waiting
        "installing": asked to install it; Android tells nobody how far it is
    "android_waiting_since": "2026-12-20"
    "android_support_end": "2027-03-01"
        the end of Google's security updates for this version of Android, from
        endoflife.date (MIT licence). Guppy brings the dates with it; no
        device asks that site.

All of this comes from the tablet: what does not have exactly this form is
dropped (clean()). The warnings are worded here.
"""

import re
from datetime import date, timedelta

KEYS = ("image_state", "android_version", "android_patch", "android_state", "android_waiting_since", "android_support_end")
PREFIX = "Guppy "       # of a tablet's "image_version"
STATES = {"image_state": ("current", "loading", "waiting"), "android_state": ("current", "waiting", "installing")}
PATCH_DAYS = 180        # a security patch level older than this gets a warning
FIRST_PATCH = date(2015, 10, 1)     # Android has had patch levels since then
LAST_END = date(2099, 12, 31)
ANDROID_VERSION = re.compile(r"[1-9][0-9]?(\.[0-9]{1,2}){0,2}")
DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def tr(english, german):
    """Only the app words anything; the service, which checks the reports, does not need this module."""
    import goldfish_common
    return goldfish_common.tr(english, german)


def day(value):
    """"2026-11-05" as a date, or None."""
    if not isinstance(value, str) or not DAY.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def is_tablet(device):
    version = device.get("image_version")
    return isinstance(version, str) and version.startswith(PREFIX)


def clean(data, today=None):
    """The fields of a tablet's report that have the right form; {} for every
    other device."""
    if not isinstance(data, dict) or not is_tablet(data):
        return {}
    today, result = today or date.today(), {}
    if isinstance(data.get("android_version"), str) and ANDROID_VERSION.fullmatch(data["android_version"]):
        result["android_version"] = data["android_version"]
    for key, states in STATES.items():
        if data.get(key) in states:
            result[key] = data[key]
    # A patch level may lie a little ahead; the clock of a tablet may be wrong.
    latest = {"android_patch": today + timedelta(days=62), "android_support_end": LAST_END}
    if result.get("android_state") in ("waiting", "installing"):
        latest["android_waiting_since"] = today + timedelta(days=1)
    for key, last in latest.items():
        value = day(data.get(key))
        if value and FIRST_PATCH <= value <= last:
            result[key] = data[key]
    return result


def day_text(value):
    return value.strftime(tr("%Y-%m-%d", "%d.%m.%Y"))


def lines(device):
    """[(name, text)]: the two versions with their states, or [] if the
    device does not report them apart."""
    if not is_tablet(device) or not device.get("android_version"):
        return []
    guppy = {"current": tr("up to date", "aktuell"), "loading": tr("update is loading", "Update wird geladen"),
             "waiting": tr("update waiting", "Update wartet")}.get(device.get("image_state"))
    since = day(device.get("android_waiting_since"))
    # Android does not tell whether it is up to date, only what its maker has reported.
    android = {"current": tr("no update reported", "kein Update gemeldet"), "installing": tr("update started", "Update angestoßen"),
               "waiting": tr("update waiting", "Update wartet") + (tr(" since ", " seit ") + day_text(since) if since else "")
               }.get(device.get("android_state"))
    return [("Guppy", " · ".join(filter(None, [device["image_version"].removeprefix(PREFIX), guppy]))),
            ("Android", " · ".join(filter(None, [device["android_version"], android])))]


def warnings(device, today=None):
    """In words: Android without security updates, and an old patch level."""
    today, result = today or date.today(), []
    version, end, patch = device.get("android_version"), day(device.get("android_support_end")), day(device.get("android_patch"))
    if version and end and end < today:
        result.append(tr(f"Android {version} no longer gets security updates. They ended on {day_text(end)} (source: endoflife.date).",
                         f"Android {version} bekommt seit dem {day_text(end)} keine Sicherheitsupdates mehr "
                         "(Quelle: endoflife.date)."))
    if patch and (today - patch).days > PATCH_DAYS:
        result.append(tr(f"The security patch level is from {day_text(patch)}, more than {PATCH_DAYS} days ago.",
                         f"Der Sicherheitsstand ist vom {day_text(patch)}, älter als {PATCH_DAYS} Tage."))
    return result
