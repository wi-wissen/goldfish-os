#!/usr/bin/env bash
# The part "accounts" of the school server test: stage S1, the update
# channels, S2 (settings, server change), S4 (accounts, folders, passwords) and
# S6 (beste.schule). One of the three jobs of the workflows; see
# SERVER_STAGES in server-test.sh.
#
#   server-accounts-only.sh IMAGE WORKDIR
SERVER_STAGES=accounts exec "$(dirname "$0")/server-test.sh" "$@"
