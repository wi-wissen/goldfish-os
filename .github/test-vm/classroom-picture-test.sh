#!/usr/bin/env bash
# Only the picture of Klassenraum's large view for the website, with a text
# in Marmota Office on the pupil device (classroom-picture-checks.sh), taken
# with the VMs of the test of "Bildschirm zeigen" (workflow "Test school
# server (fast)", input script).
#
#   classroom-picture-test.sh IMAGE WORKDIR
GOLDFISH_SHOW_ONLY=picture exec "$(dirname "$0")/classroom-show-test.sh" "$@"
