#!/usr/bin/env bash
# The school server test with only the checks of stage S1 and stage S5, to
# try stage S5 faster (workflow "Test school server (fast)", input script).
#
#   server-s5-only.sh IMAGE WORKDIR
SERVER_STAGES=s5 exec "$(dirname "$0")/server-test.sh" "$@"
