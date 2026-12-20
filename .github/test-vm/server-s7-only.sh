#!/usr/bin/env bash
# The school server test with only the checks of stage S1 and stage S7, to
# try stage S7 faster (workflow "Test school server (fast)", input script).
#
#   server-s7-only.sh IMAGE WORKDIR
SERVER_STAGES=s7 exec "$(dirname "$0")/server-test.sh" "$@"
