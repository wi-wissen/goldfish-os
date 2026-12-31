#!/usr/bin/env bash
# The VM test with only the checks of the printers (check 27: rooms.json, the
# fake printer in the network), besides what always runs (installation, first
# boot, check 1); the apps (check 16) are left out. Meant for the workflow
# "Test school server (fast)": the published image with the branch laid over
# it.
#
#   printers-only.sh IMAGE WORKDIR
GOLDFISH_TEST_ONLY=printers GOLDFISH_TEST_SKIP_APPS=1 exec "$(dirname "$0")/run-test.sh" "$1" "$2"
