#!/usr/bin/env bash
# The VM test with only the checks of Device setup's page USB stick (check
# 34, stick-test.sh), besides what always runs (installation, first boot,
# check 1, the apps). Meant for the workflow "Test school server (fast)",
# input script: the published image with the branch laid over it.
#
#   stick-only.sh IMAGE WORKDIR
GOLDFISH_TEST_ONLY=stick exec "$(dirname "$0")/run-test.sh" "$1" "$2"
