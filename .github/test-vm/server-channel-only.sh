#!/usr/bin/env bash
# The school server test with only the checks of stage S1 and of the update
# channels, to try them faster (workflow "Test school server (fast)", input
# script).
#
#   server-channel-only.sh IMAGE WORKDIR
SERVER_STAGES=channel exec "$(dirname "$0")/server-test.sh" "$@"
