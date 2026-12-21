#!/usr/bin/env bash
# The VM test of "Bildschirm zeigen" with only check 13 (the block
# "Netzlaufwerke und LocalSend", classroom-localsend-checks.sh), to try it
# faster (workflow "Test school server (fast)", input script).
#
#   classroom-localsend-test.sh IMAGE WORKDIR
GOLDFISH_SHOW_ONLY=localsend exec "$(dirname "$0")/classroom-show-test.sh" "$@"
