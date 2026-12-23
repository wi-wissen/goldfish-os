#!/usr/bin/env bash
# The VM test of "Bildschirm zeigen" with only check 14 (the switch
# "Webfilter", classroom-webfilter-checks.sh), to try it faster (workflow
# "Test school server (fast)", input script).
#
#   classroom-webfilter-test.sh IMAGE WORKDIR
GOLDFISH_SHOW_ONLY=webfilter exec "$(dirname "$0")/classroom-show-test.sh" "$@"
