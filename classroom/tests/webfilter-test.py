#!/usr/bin/python3
"""The web filter on a pupil device (goldfish_classroom_webfilter*.py) without
a VM: the settings, the service, "only the school's programs", the guard for
Firefox. Needs root and a mount namespace of its own:

    unshare --mount python3 classroom/tests/webfilter-test.py [ACCOUNT]

ACCOUNT (default: schule, made if it is missing) must not run anything that
may not be ended. Prints one line per check; the exit status says whether all
are right."""

import json
import os
import pwd
import shutil
import subprocess
import sys
import time
import urllib.request

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."), "/usr/lib/goldfish"]
import goldfish_classroom_webfilter as settings  # noqa: E402
import goldfish_classroom_webfilter_pupil as pupil  # noqa: E402

USER = sys.argv[1] if len(sys.argv) > 1 else "schule"
STATE = "/run/goldfish-webfilter-test/webfilter.json"
ADDRESS = ("127.0.0.1", 911)   # not the port of a daemon that runs here
failed = 0


def check(ok, text):
    global failed
    failed += not ok
    print(f"{'ok  ' if ok else 'FAIL'} {text}", flush=True)


def wait(condition, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.2)
    return False


def ask(query="?applied=0&categories=ai,games"):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
            "http://%s:%d/state" % ADDRESS + query, timeout=5) as answer:
        return json.load(answer)


def as_user(*command, **options):
    return subprocess.Popen(["setpriv", f"--reuid={entry.pw_uid}", f"--regid={entry.pw_gid}", "--clear-groups",
                             *command], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, cwd="/", **options)


def runs(path):
    return as_user("sh", "-c", f"exec {path} 0").wait(10) == 0


# The settings
for text, wanted in (("example.org", "example.org"), (" https://www.Example.org/a/?b#c ", "example.org/a"),
                     ("*.example.org", "example.org"), ("https://de.wikipedia.org/wiki/Goldfisch", "de.wikipedia.org/wiki/Goldfisch"),
                     ("bücher.example", "xn--bcher-kva.example"), ("de", None), ("", None), ("a b.de", None),
                     ("ftp://example.org", None), ("192.0.2.1", None), ("example..org", None), (7, None)):
    check(settings.site(text) == wanted, f"entry {text!r}: {settings.site(text)!r}")
check(settings.shown("xn--bcher-kva.example/a%20b") == "bücher.example/a b", "an entry is shown with umlauts")
check(settings.clean({"mode": "off"}) is None and settings.clean([]) is None, "settings that are none")
check(settings.clean({"mode": "allow", "categories": ["ai", "x"], "allow": ["a.de", "A.de", 5]}) ==
      {"mode": "allow", "categories": ["ai"], "block": [], "allow": ["a.de"]}, "settings are cleaned")

try:
    entry = pwd.getpwnam(USER)
except KeyError:
    subprocess.run(["useradd", "--create-home", USER], check=True)
    entry = pwd.getpwnam(USER)
subprocess.run(["mount", "--make-rprivate", "/"], check=True)
home = os.path.realpath(entry.pw_dir)
stick = f"/run/media/{USER}/STICK"
os.makedirs(stick, exist_ok=True)
subprocess.run(["mount", "-t", "tmpfs", "-o", "mode=1777", "stick", stick], check=True)
programs = [f"{home}/program", f"/var/tmp/{USER}-program", f"{stick}/program"]
for program in programs:
    shutil.copy("/usr/bin/sleep", program)
    os.chown(program, entry.pw_uid, entry.pw_gid)

pupil.FIREFOX_START, pupil.FIREFOX_SILENT = 4, 3
closed = []
filter_ = pupil.Webfilter(USER, lambda: closed.append(1), ADDRESS, STATE)
check(ask() == {"version": 1, "revision": "0", "mode": "off"}, "the service answers while the filter is off")
check(all(map(runs, programs)), "off: own programs run from the home, /var/tmp and a stick")
foreign = as_user(programs[0], "300")
own = as_user("/usr/bin/sleep", "300")
time.sleep(0.5)

wanted = {"mode": "block", "categories": ["ai"], "block": ["example.org"], "allow": ["wikipedia.org"]}
check(filter_.set(True, wanted) is True, "switched on")
answer = ask()
check(answer == {"version": 1, "revision": "1", "mode": "block", "categories": ["ai"], "block": ["example.org"],
                 "allow": []}, f"the service says what is blocked: {answer}")
check(wait(lambda: foreign.poll() is not None), "a foreign program that was running is ended")
check(own.poll() is None, "a program of the system goes on")
check(not any(map(runs, programs)), "on: own programs do not start any more")
check(runs("/usr/bin/sleep"), "on: programs of the system start")
second = f"/run/media/{USER}/SECOND"
os.makedirs(second, exist_ok=True)
subprocess.run(["mount", "-t", "tmpfs", "-o", "mode=1777", "second", second], check=True)
shutil.copy("/usr/bin/sleep", f"{second}/program")
check(wait(lambda: not runs(f"{second}/program")), "a stick plugged in later is covered, too")

again = pupil.Webfilter.__new__(pupil.Webfilter)
filter_.server.shutdown()
filter_.server.server_close()
filter_.on = False   # the old daemon is gone, its file is there
again.__init__(USER, lambda: closed.append(1), ADDRESS, STATE)
check(again.on and again.settings == wanted, "a restarted daemon goes on with it")
filter_ = again

# A Firefox of the system: a root-owned program of that name.
os.makedirs("/usr/lib/goldfish-webfilter-test", exist_ok=True)
fake = "/usr/lib/goldfish-webfilter-test/firefox-bin"
shutil.copy("/usr/bin/sleep", fake)
firefox = as_user(fake, "300")
end = time.monotonic() + 12
while time.monotonic() < end:
    ask()
    time.sleep(1)
check(firefox.poll() is None and not closed, "Firefox whose extension calls stays")
check(wait(lambda: firefox.poll() is not None, 15) and closed == [1] and filter_.closed == 1,
      "Firefox whose extension is silent is closed, once, and reported")
shutil.rmtree("/usr/lib/goldfish-webfilter-test")

check(filter_.set(True, {"mode": "allow", "allow": ["schulki.de"]}) and
      ask()["mode"] == "allow" and ask()["allow"] == ["schulki.de"], "changed to allowed pages only")
check(filter_.set(False) is False and ask()["mode"] == "off" and not os.path.exists(STATE), "switched off")
check(all(map(runs, programs)) and runs(f"{second}/program"), "off again: own programs run")
own.kill()
for program in programs[:2]:
    os.unlink(program)
print("FAILED" if failed else "all right")
sys.exit(bool(failed))
