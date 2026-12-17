# shellcheck shell=bash disable=SC2015
# The large view ("Ansehen") and remote control ("Steuern") of the classroom
# management: sourced by in-container.sh after the app's checks, with its
# helpers (pass, fail, schule, prop, peer) and the pupil side running.

echo "== large view: RFB server and client"
python3 "$src/classroom/tests/rfb-test.py" > "$out/rfb-test.txt" 2>&1 || true
cat "$out/rfb-test.txt"
grep -q "^FAIL" "$out/rfb-test.txt" && failed=1
grep -q "^PASS" "$out/rfb-test.txt" || fail "rfb-test.py did not run ($out/rfb-test.txt)"
