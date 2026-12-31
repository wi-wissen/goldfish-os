#!/usr/bin/env bash
# One part of the long VM test (run-test.sh). The parts run side by side, each
# with a VM of its own (test-vm.yml): together they are all groups of checks,
# and a failure ends only its own part.
#
#   run-part.sh PART IMAGE WORKDIR
#   run-part.sh --groups PART        the groups of the part
#
# Every part installs the image and its apps (check 16) first. A new group
# in run-test.sh needs a place here; test-workflows-logic.py checks it.
set -euo pipefail

groups() {
    case "$1" in
        system) echo timers,system,printers ;;
        desktop) echo desktop,login,layout ;;
        apps) echo apps,office ;;
        web) echo firefox,netdrives,reset ;;
        classroom) echo classroom,stick ;;
        *) echo "run-part.sh: unknown part '$1'" >&2; return 1 ;;
    esac
}

if [ "$1" = --groups ]; then
    groups "$2"
    exit
fi
GOLDFISH_TEST_ONLY=$(groups "$1")
export GOLDFISH_TEST_ONLY
exec "$(dirname "$0")/run-test.sh" "$2" "$3"
