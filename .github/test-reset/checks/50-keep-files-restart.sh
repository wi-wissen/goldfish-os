#!/usr/bin/env bash
# The start after 40-keep-files.sh, which left a session running: its files
# are kept without a sign-out.
set -euo pipefail
source /repo/.github/test-reset/lib.sh
kept=/var/lib/goldfish/kept-files
[ ! -e "$home/Downloads/before-the-power-cut.txt" ] || fail "the home was not reset"
for _ in $(seq 100); do [ -n "$(ls -A "$layers/old")" ] || break; sleep 0.1; done
file=$(find "$kept" -type f)
[ "${file##*/}" = before-the-power-cut.txt ] && [ "$(cat "$file")" = unsaved ] || fail "the files of the session before the restart were not kept: $(ls -R "$kept")"
[[ $file == *" bis "* ]] || fail "the folder does not name the time: $file"
pass "after a restart without a sign-out the files are kept too"
rm -r /var/test-config
