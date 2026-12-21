#!/usr/bin/env bash
# The VM test with only the checks of signing in on the login screen (check
# 33, login-test.sh), besides what always runs (installation, first boot,
# check 1); the apps (check 16) are left out. Meant for the workflow "Test
# school server (fast)", input script: the published image with the branch
# laid over it.
#
#   login-only.sh IMAGE WORKDIR
GOLDFISH_TEST_ONLY=login GOLDFISH_TEST_SKIP_APPS=1 exec "$(dirname "$0")/run-test.sh" "$1" "$2"
