#!/usr/bin/python3
"""VM test of stage S6 (server-bestschule-test.sh), run as root on the
server VM: plays the admin's browser for the import from beste.schule
against the stand-in server (beste-schule-standin.py).

    bs-drive.py browse URI-FILE
        follows the address the app wrote (--beste-schule URI-FILE): the
        stand-in's authorize answer, then its redirect to the app's
        loopback address
    bs-drive.py import [--client-id ID] [--apply keep|lock|delete [--keep-group NAME]]
        one import through the app's root helper, as the app does it:
        beste_status, beste_start, the browser, beste_poll until done,
        beste_apply if asked (--keep-group: every group that is no longer in
        the source is deleted, except NAME); prints the answers as one JSON
        object
"""

import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

HELPER = "/usr/libexec/goldfish-server/goldfish-server-admin"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def browse(uri):
    """The authorize address answers 302 to http://127.0.0.1:<port>/callback."""
    try:
        urllib.request.build_opener(NoRedirect).open(uri, timeout=30)
        return "no redirect"
    except urllib.error.HTTPError as answer:
        location = answer.headers.get("Location") if answer.code == 302 else None
        if not location:
            return f"authorize answered {answer.code}"
    if not location.startswith("http://127.0.0.1:"):
        return "redirect not to the loopback address"
    with urllib.request.urlopen(location, timeout=30) as page:
        return f"callback {page.status}"


def main():
    args = sys.argv[1:]
    if args[:1] == ["browse"]:
        with open(args[1], encoding="utf-8") as f:
            print(browse(f.read().strip()))
        return 0
    client = args[args.index("--client-id") + 1] if "--client-id" in args else ""
    apply = args[args.index("--apply") + 1] if "--apply" in args else ""
    helper = subprocess.Popen([HELPER], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    helper.stdout.readline()

    def ask(request):
        helper.stdin.write(json.dumps(request) + "\n")
        helper.stdin.flush()
        return json.loads(helper.stdout.readline() or "{}")
    out = {"status": ask({"command": "beste_status"})}
    start = ask({"command": "beste_start", "client_id": client})
    out["start"] = {k: v for k, v in start.items() if k != "uri"}
    if "uri" in start:
        out["browser"] = browse(start["uri"])
        if out["browser"] != "callback 200":
            ask({"command": "beste_cancel"})
        answer = {}
        for _ in range(240):
            if out["browser"] != "callback 200":
                break
            answer = ask({"command": "beste_poll"})
            if answer.get("state") not in ("waiting", "loading"):
                break
            time.sleep(0.5)
        out["poll"] = answer
        if apply and answer.get("state") == "done":
            delete = []
            if "--keep-group" in args:
                keep = args[args.index("--keep-group") + 1]
                delete = [g["id"] for g in answer["preview"]["missing_groups"] if g["name"] != keep]
            out["apply"] = ask({"command": "beste_apply", "missing": apply, "delete_groups": delete})
    helper.stdin.close()
    helper.wait(timeout=30)
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
