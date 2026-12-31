#!/usr/bin/env bash
# The VM test with only the checks of the reset after signing out (check 35,
# reset-test.sh), besides what always runs (installation, first boot, check
# 1, the apps, which must run on the new home). Meant for the workflow "Test
# school server (fast)", input script: the published image with the branch
# laid over it.
#
#   reset-only.sh IMAGE WORKDIR
GOLDFISH_TEST_ONLY=reset exec "$(dirname "$0")/run-test.sh" "$1" "$2"
