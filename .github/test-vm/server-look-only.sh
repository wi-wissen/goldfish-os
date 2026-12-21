#!/usr/bin/env bash
# The school server test with only the checks of stage S1, of "Darstellung"
# (server-appearance-test.sh) and of stage S7 (whose backup must keep the file), to
# try Darstellung faster (workflow "Test school server (fast)", input script).
#
#   server-look-only.sh IMAGE WORKDIR
SERVER_STAGES=look exec "$(dirname "$0")/server-test.sh" "$@"
