#!/usr/bin/env python3
"""Which fast VM tests (test-server.yml) a push needs.

    git diff --name-only BASE HEAD | which-tests.py    a JSON list of names
    which-tests.py --all                               all names
    which-tests.py --script NAME                       the script of a test

Each test is one job. The first rule below that fits a changed file names its
tests; a file that belongs to the image and fits no rule gets all of them, so
that a new part is tested before somebody thinks of this list. What is not part of
the image and no test needs none. The full test of an image build
(test-vm.yml) always runs everything.
"""

import json
import re
import sys

TESTS = {
    "accounts": "server-accounts-only.sh",
    "teacher": "server-s5-only.sh",
    "look": "server-look-only.sh",
    "cache": "server-cache-test.sh",
    "secrets": "secrets-test.sh",
    "classroom": "classroom-blocks-fast-test.sh",
    "show": "classroom-show-test.sh",
    "netdrives": "netdrives-fast-test.sh",
    "stick": "stick-only.sh",
    "login": "login-only.sh",
    "reset": "reset-only.sh",
    "layout": "layout-fast-test.sh",
    "office": "office-fast-test.sh",
    "printers": "printers-only.sh",
    "release": "",  # the release and the signature in a local registry, without a VM
}
SERVER = ["accounts", "teacher", "look", "cache"]
ALL = list(TESTS)

# (pattern of the whole path, tests)
RULES = [
    # Tests and documents
    (r".*\.md|docs/.*|site/.*|SECURITY\.md|LICENSE|branding/.*", []),
    (r"build/(site-guides/.*|site-docs\.py|check-.*)", []),
    (r"(server|classroom)/tests/.*", []),
    (r"\.github/test-vm/(test-(signing|promote)\.sh)|\.github/(sign-.*|promote-image)\.sh|build/image-signing\.py", ["release"]),
    (r"\.github/test-vm/test-.*-logic\.py|\.github/test-vm/(sections|which-tests)\.py|\.github/test-vm/(run-part|choose-image)\.sh", []),
    (r"\.github/test-vm/server-cache.*", ["cache"]),
    (r"\.github/test-vm/server-(accounts|bestschule|s2).*", ["accounts"]),
    (r"\.github/test-vm/(server-s5|s5-).*", ["teacher"]),
    (r"\.github/test-vm/server-(look|appearance).*", ["look"]),
    (r"\.github/test-vm/server.*", ["accounts", "teacher", "look"]),
    (r"\.github/test-vm/secrets.*", ["secrets"]),
    (r"\.github/test-vm/classroom-(show|localsend|picture|webfilter).*", ["show"]),
    (r"\.github/test-vm/classroom.*", ["classroom"]),
    (r"\.github/test-vm/netdrives.*", ["netdrives"]),
    (r"\.github/test-vm/stick.*", ["stick"]),
    (r"\.github/test-vm/(login|pam-).*", ["login", "reset"]),
    (r"\.github/test-vm/reset.*", ["reset"]),
    (r"\.github/test-vm/(rights-.*|test-admin-logic\.py|test-school-key\.py)", []),   # by hand, or in every run
    (r"\.github/test-(reset|services)/.*", []),   # run by hand, in containers
    (r"\.github/test-vm/layout.*", ["layout"]),
    (r"\.github/test-vm/(printers|mdns-).*|\.github/test-printers/.*", ["printers"]),
    (r"\.github/test-vm/(office|make-office|make-test-docx|marmota).*", ["office"]),
    (r"\.github/test-vm/run-test\.sh", ["classroom", "netdrives", "stick", "login", "reset", "layout", "office", "printers"]),
    (r"\.github/(test-vm/migration-test\.sh|test-vm/day-test\.sh|test-stick/.*|main-unchanged\.sh)", []),
    (r"\.github/workflows/(?!test-server\.yml).*|\.github/dependabot\.yml", []),
    # The school server
    (r"server/(cache/.*|goldfish_cache\.py|goldfish-cache-client|goldfish_android_cache\.py|system/.*cache.*)", ["cache"]),
    (r"server/(containers\.list|newest-containers\.py|goldfish-old-containers)", ["accounts", "cache"]),
    (r"server/(goldfish_accounts|goldfish_server_accounts|goldfish_bestschule)\.py|server/(words/.*|goldfish-server-session|system/goldfish-samba.*)",
     ["accounts", "teacher", "netdrives"]),
    (r"server/(goldfish_server_classroom\.py|system/.*classroom.*)", ["teacher"]),
    (r"server/(goldfish_android\.py|goldfish_free_apps\.py)", ["accounts", "cache"]),
    (r"(server/.*|build/87-server\.sh)", SERVER + ["secrets"]),
    # Classroom management and My files
    (r"classroom/(goldfish-classroom-prepare|goldfish-classroom-session|system/.*)", ["classroom", "show", "teacher", "secrets"]),
    (r"classroom/.*|build/86-classroom\.sh", ["classroom", "show", "teacher"]),
    (r"netdrives/.*|build/85-netdrives\.sh", ["netdrives", "accounts"]),
    # The system
    (r"system/usr/lib/goldfish/goldfish_secrets\.py|system/.*goldfish-secrets.*", ["secrets", "accounts"]),
    (r"system/usr/lib/goldfish/goldfish_school_key\.py|system/usr/libexec/goldfish/goldfish-askpass",
     ["classroom", "show", "teacher", "accounts", "secrets"]),
    (r"system/usr/bin/goldfish-(device-setup|device-info|update-now)", ["accounts", "look", "cache", "stick"]),
    (r"system/usr/libexec/goldfish/goldfish-apps|system/.*goldfish-apps.*|build/required-hosts\.py", ["cache"]),
    (r"system/usr/lib/goldfish/goldfish_update\.py|system/usr/libexec/goldfish/goldfish-(update|image-signature).*",
     ["look", "secrets"]),
    (r"system/usr/lib/goldfish/goldfish_appearance\.py|system/.*(wallpaper|Appearance).*", ["look"]),
    (r"system/usr/libexec/goldfish/goldfish-(reset-home|home-.*)|build/login-lock\.sh"
     r"|system/usr/lib/systemd/system/goldfish-(guest-session|home-cleanup|reset-home).*", ["reset", "login", "accounts"]),
    (r"system/.*goldfish-printer.*", ["printers"]),
    (r"system/etc/gdm/.*|system/.*greeter-power.*|system/usr/lib/systemd/system/gdm.*", ["login"]),
    (r"build/88-layouts\.sh|config/dconf/.*", ["layout"]),
    (r"installer/.*", []),
]


def tests_for(files):
    """The names of the tests for the changed FILES, in the order of TESTS."""
    wanted = set()
    for path in files:
        for pattern, tests in RULES:
            if re.fullmatch(pattern, path):
                wanted.update(tests)
                break
        else:
            return ALL
    return [test for test in TESTS if test in wanted]


if __name__ == "__main__":
    if sys.argv[1:2] == ["--script"]:
        print(TESTS[sys.argv[2]])
    elif sys.argv[1:] == ["--all"]:
        print(json.dumps(ALL))
    else:
        print(json.dumps(tests_for(line.strip() for line in sys.stdin if line.strip())))
