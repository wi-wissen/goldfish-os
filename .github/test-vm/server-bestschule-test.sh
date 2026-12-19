# shellcheck shell=bash
# shellcheck disable=SC2154 # ip, work, artifacts, admin_password: set by server-test.sh
# VM test of the school server, stage S6 of docs/SPEC.md: the import from
# beste.schule. Sourced by server-test.sh after the checks of stage S4; uses
# its server VM (r12-01), variables and helpers (admin, server_app_stop,
# gui, screenshot). S4 ends with the role switched off: it is switched on
# again first.
#
# beste.schule itself is played by a stand-in server on the server VM
# (beste-schule-standin.py: the OAuth sign-in with PKCE and the API answers
# in the recorded shapes, invented people, HTTPS with a certificate the VM
# trusts, https://beste-schule.test:8443 through /etc/goldfish/beste-schule-url),
# and the admin's browser by bs-drive.py (the authorize address, then the
# redirect to the loopback address of the app's root helper).
#
# Checks "S6 check N" (artifacts start with s6-):
#   1. no client id in school.env: the app asks for it, signs in and shows
#      the preview (9 Schüler:innen, 3 Lehrer:innen, every page of the
#      pupils fetched); nothing changes before Übernehmen
#   2. the import: the meta groups become classes, the others groups, every
#      group is created with its folder; accounts keep beste.schule's id
#   3. the next school year (new group ids, class 5b renamed to 5c, a pupil
#      who left, a changed last name): the same preview as CSV, usernames
#      stay, no second class of the same name, the pupil who left is locked
#   4. an access token that expires during the download is refreshed once;
#      a refused refresh ends with an error and changes nothing
#   5. a user who does not see the whole school is refused before any pupil
#      is read; a wrong client id is refused by beste.schule
#   6. the client id of school.env wins over the one entered in the app, and
#      the app does not ask then
#   7. no token and no sensitive field (phone numbers, tags) on the server's
#      disk, in its journal or in the process list; the helper runs as root

bs_url=https://beste-schule.test:8443
bs_dir=/root/bs-standin
bs_scenario() { vm_root server "printf '%s' '$1' > $bs_dir/scenario.json"; }
bs_import() { vm_root server "python3 /root/bs-drive.py import $*"; }
bs_log() { vm_root server "cat $bs_dir/requests.log"; }
bs_log_clear() { vm_root server ": > $bs_dir/requests.log"; }
accounts_json() { admin '{"command": "accounts"}'; }
# The import dialog of the app, signed in at once (--beste-schule): a
# screenshot while it waits for the browser, then one of the preview.
bs_app() { # WAITING-SCREENSHOT RESULT-SCREENSHOT [OPTIONS]
    vm_root server "rm -f /root/s6-report.json /root/bs-uri.txt"
    gui server goldfish-test-s6 "/usr/libexec/goldfish-server/goldfish-server-app --page konten --report /root/s6-report.json --beste-schule /root/bs-uri.txt ${3:-}"
    for _ in $(seq 40); do vm_root server "test -s /root/s6-report.json" && break; sleep 2; done
    vm_root server "test -s /root/bs-uri.txt" || fail "the app did not start the sign-in at beste.schule (${1})"
    echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-server.sock" > /dev/null
    sleep 2
    [ -n "$1" ] && screenshot server "$1" && site_shot server "${1%.png}"
    vm_root server "pgrep -f goldfish-server-admin | head -n 1 | xargs -I{} awk '/^Uid:/ {print \$2}' /proc/{}/status" > "$work/s6-helper-uid"
    vm_root server "python3 /root/bs-drive.py browse /root/bs-uri.txt" > "$artifacts/s6-browser.txt" 2>&1 || true
    for _ in $(seq 40); do
        vm_root server "jq -e '.beste or .beste_error' /root/s6-report.json" > /dev/null 2>&1 && break
        sleep 2
    done
    sleep 2
    screenshot server "$2"
    site_shot server "${2%.png}"
    vm_root server "cat /root/s6-report.json" > "$artifacts/s6-report-${2%.png}.json"
    gui_stop server goldfish-test-s6
}

log "S6: the stand-in for beste.schule"
for _ in $(seq 60); do vm_root server "test -S /run/goldfish-server/admin.sock" && break; sleep 2; done
for file in beste-schule-standin.py bs-drive.py; do
    vm_root server "base64 -d > /root/$file <<< $(base64 -w0 "$here/$file")"
done
vm_root server "set -e
    mkdir -p -m 0700 $bs_dir
    cd $bs_dir
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 2 -subj /CN=beste-schule.test \
        -addext subjectAltName=DNS:beste-schule.test -keyout key.pem -out cert.pem 2> /dev/null
    cp cert.pem /etc/pki/ca-trust/source/anchors/goldfish-test-beste-schule.pem
    update-ca-trust
    grep -q beste-schule.test /etc/hosts || echo '127.0.0.1 beste-schule.test' >> /etc/hosts
    printf '%s\n' '$bs_url' > /etc/goldfish/beste-schule-url
    : > requests.log
    systemd-run --quiet --unit=goldfish-test-beste-schule python3 /root/beste-schule-standin.py 8443 \
        $bs_dir/cert.pem $bs_dir/key.pem $bs_dir" ||
    fail "the stand-in for beste.schule could not be set up"
bs_scenario '{"clients": ["4711"], "year": 1}'
# Through the VM's certificate trust: 401 without a token.
for _ in $(seq 30); do
    [ "$(vm_root server "curl -s -o /dev/null -w '%{http_code}' $bs_url/api/school" 2> /dev/null)" = 401 ] && break
    sleep 1
done
[ "$(vm_root server "curl -s -o /dev/null -w '%{http_code}' $bs_url/api/school")" = 401 ] || {
    vm_root server "systemctl status --no-pager goldfish-test-beste-schule; journalctl --no-pager -u goldfish-test-beste-schule" > "$artifacts/s6-standin.txt" 2>&1
    fail "the stand-in for beste.schule does not answer over HTTPS with the VM's trust (s6-standin.txt)"
}
before=$(accounts_json | jq '.accounts | length')

# --- 1. The app: client id, sign-in, preview ----------------------------------------------

log "S6 check 1: the app signs in at beste.schule and shows the preview"
vm_root server "grep -q '^BESTE_SCHULE_CLIENT_ID=.' /usr/share/goldfish/school.env" &&
    fail "the image's school.env has a client id; this check needs it empty"
bs_app app-import-beste-anmelden.png app-import-beste-vorschau.png "--client-id 4711"
report="$artifacts/s6-report-app-import-beste-vorschau.json"
[ "$(cat "$work/s6-helper-uid")" = 0 ] || fail "the app's root helper does not run as root (uid $(cat "$work/s6-helper-uid"))"
jq -e '.client_id_shown == true and .beste.counts == {"pupils": 9, "teachers": 3, "classes": 3, "groups": 6}
       and .import_preview.new == 12 and .import_preview.changed == 0' "$report" > /dev/null ||
    fail "the app does not show the preview of 9 Schüler:innen and 3 Lehrer:innen with the Client-ID field ($(basename "$report"), app-import-beste-vorschau.png)"
bs_log > "$artifacts/s6-1-requests.log"
for page in 1 2 3; do
    grep -q "GET /api/students?include=groups&page=${page} 200" "$artifacts/s6-1-requests.log" ||
        fail "page ${page} of the pupils was not fetched (s6-1-requests.log)"
done
grep -q 'POST /oauth/token authorization_code 200' "$artifacts/s6-1-requests.log" || fail "no token exchange with PKCE (s6-1-requests.log)"
[ "$(accounts_json | jq '.accounts | length')" = "$before" ] || fail "the preview changed accounts before Übernehmen"
vm_root server "stat -c '%U %a' /var/lib/goldfish-server/beste-schule.json" > "$artifacts/s6-1-settings.txt"
[ "$(cat "$artifacts/s6-1-settings.txt")" = "root 600" ] || fail "the entered client id is not kept root only (s6-1-settings.txt)"
pass "the app asks for the Client-ID (app-import-beste-anmelden.png), signs in with PKCE through the loopback address of its root helper (uid 0), reads all 3 pages of the pupils and shows the preview: 12 new, 3 classes, 6 groups (app-import-beste-vorschau.png); nothing changed before Übernehmen"

# --- 2. The import --------------------------------------------------------------------------

log "S6 check 2: the import creates classes, groups and accounts"
bs_log_clear
bs_import --apply keep > "$artifacts/s6-2-import.json"
jq -e '.poll.state == "done" and (.apply.result.new | length) == 12' "$artifacts/s6-2-import.json" > /dev/null ||
    fail "the import from the stand-in did not create 12 accounts (s6-2-import.json)"
accounts_json > "$artifacts/s6-2-accounts.json"
# Chor was there from the CSV import (S4 check 10): matched by name, not made twice.
jq -e '[.groups[] | select(.name | IN("5a", "5b", "6a", "5EN1", "6LA", "Chor", "Schülerzeitung", "11bio1", "11BIO1"))
       | {(.name): .kind}] | add ==
       {"5a": "class", "5b": "class", "6a": "class", "5EN1": "group", "6LA": "group", "Chor": "group", "Schülerzeitung": "group",
        "11bio1": "group", "11BIO1": "group"}' \
    "$artifacts/s6-2-accounts.json" > /dev/null ||
    fail "the meta groups are not the classes and the others not the groups (s6-2-accounts.json)"
jq -e '.accounts[] | select(.username == "paul.abend" and .external_id == "student:101" and .source == "beste.schule"
       and .class == "5a" and (.groups | sort) == ["5EN1", "5a", "Chor"] and .role == "pupil" and .password == "first")' \
    "$artifacts/s6-2-accounts.json" > /dev/null || fail "paul.abend is not a Schüler:in of 5a with 5EN1 and Chor and beste.schule's id (s6-2-accounts.json)"
jq -e '.accounts[] | select(.username == "clara.kuehn" and .role == "teacher" and .external_id == "teacher:9001"
       and (.groups | sort) == ["5EN1", "5a", "Chor"])' "$artifacts/s6-2-accounts.json" > /dev/null ||
    fail "clara.kuehn is not a Lehrer:in of 5a, 5EN1 and Chor (s6-2-accounts.json)"
for g in 5a 5b Schülerzeitung 11bio1 11BIO1; do
    vm_root server "test -d '/var/srv/goldfish/gruppen/$(share_of "$g")'" || fail "the group folder of ${g} is missing"
done
[ "$(share_of 11bio1)" != "$(share_of 11BIO1)" ] || fail "11bio1 and 11BIO1 share one folder"
pass "import from beste.schule: 9 Schüler:innen and 3 Lehrer:innen with first passwords and beste.schule's id; 5a, 5b, 6a (meta groups) are classes, 5EN1, 6LA, Chor, Schülerzeitung, 11bio1 and 11BIO1 (names that differ by case only, as at beste.schule) six groups, each with its own folder (s6-2-*.json)"

# --- 3. The next school year ----------------------------------------------------------------

log "S6 check 3: next school year: renamed class, a pupil who left"
bs_scenario '{"clients": ["4711"], "year": 2}'
bs_app "" app-import-beste-neues-jahr.png
report="$artifacts/s6-report-app-import-beste-neues-jahr.json"
jq -e '.import_preview.new == 0 and .import_preview.missing == 1 and .preview_items.missing[0].username == "noah.gans"
       and ([.preview_items.changed[].username] | sort) == ["ella.dorn", "lina.becker", "mats.claasen", "tim.ilse", "tobias.brandt"]
       and (.preview_items.changed[] | select(.username == "mats.claasen") | .changes | index("Gruppen 5b → 5c"))' "$report" > /dev/null ||
    fail "the preview of the next year does not show the renamed class, the changed name and the pupil who left ($(basename "$report"), app-import-beste-neues-jahr.png)"
bs_import --apply lock > "$artifacts/s6-3-import.json"
jq -e '.apply.result.locked == ["noah.gans"]' "$artifacts/s6-3-import.json" > /dev/null || fail "the pupil who left was not locked (s6-3-import.json)"
accounts_json > "$artifacts/s6-3-accounts.json"
jq -e '(.accounts[] | select(.username == "lina.becker") | .last_name == "Becker-Ross")
       and (.accounts[] | select(.username == "mats.claasen") | .class == "5c")
       and (.accounts[] | select(.username == "noah.gans") | .locked)
       and ([.groups[] | select(.name == "5a")] | length) == 1
       and ([.groups[] | select(.name == "Chor")] | length) == 1
       and (.groups[] | select(.name == "5c") | .kind == "class")' "$artifacts/s6-3-accounts.json" > /dev/null ||
    fail "after the next year's import: a username changed, 5c is no class, 5a is there twice or noah.gans is not locked (s6-3-accounts.json)"
pass "next school year (all group ids new): the preview in the app shows 5b → 5c, the changed last name and the pupil who left (app-import-beste-neues-jahr.png); after Übernehmen lina.becker keeps her username, 5a is one class, 5c a class, noah.gans locked"

# --- 4. Expired token -----------------------------------------------------------------------

log "S6 check 4: an expired access token"
bs_scenario '{"clients": ["4711"], "year": 2, "expire_after": 3}'
bs_log_clear
bs_import > "$artifacts/s6-4-refresh.json"
bs_log > "$artifacts/s6-4-requests.log"
{ jq -e '.poll.state == "done" and .poll.refreshed >= 1 and .poll.counts.pupils == 8' "$artifacts/s6-4-refresh.json" > /dev/null &&
    grep -q ' 401$' "$artifacts/s6-4-requests.log" && grep -q 'refresh_token 200' "$artifacts/s6-4-requests.log"; } ||
    fail "an access token that expired during the download was not refreshed (s6-4-*.json, s6-4-requests.log)"
bs_scenario '{"clients": ["4711"], "year": 2, "expire_after": 3, "refresh": false}'
count=$(accounts_json | jq '.accounts | length')
bs_import --apply keep > "$artifacts/s6-4-refused.json"
jq -e '.poll.error == "Die Anmeldung bei beste.schule ist abgelaufen." and (has("apply") | not)' "$artifacts/s6-4-refused.json" > /dev/null ||
    fail "a refused refresh does not end with 'Die Anmeldung bei beste.schule ist abgelaufen.' (s6-4-refused.json)"
[ "$(accounts_json | jq '.accounts | length')" = "$count" ] || fail "a failed download changed accounts"
pass "an access token that expired during the download is refreshed once and the download completes; a refused refresh ends with 'Die Anmeldung bei beste.schule ist abgelaufen.' and changes nothing"

# --- 5. Not allowed to see everything, wrong client -----------------------------------------

log "S6 check 5: a user who does not see the whole school; a wrong client id"
bs_scenario '{"clients": ["4711"], "year": 2, "role": "teacher"}'
bs_log_clear
bs_app "" app-import-beste-eingeschraenkt.png
jq -e '.beste_error | test("sieht nicht alle Klassen")' "$artifacts/s6-report-app-import-beste-eingeschraenkt.json" > /dev/null ||
    fail "a user who does not see the whole school was not refused (app-import-beste-eingeschraenkt.png)"
bs_log > "$artifacts/s6-5-requests.log"
grep -q '/api/students' "$artifacts/s6-5-requests.log" && fail "pupils were read for a user who does not see the whole school (s6-5-requests.log)"
bs_scenario '{"clients": ["4711"], "year": 2}'
bs_import --client-id 999 > "$artifacts/s6-5-wrong-client.json"
bs_log > "$artifacts/s6-5-requests.log"
{ jq -e '.browser == "authorize answered 401"' "$artifacts/s6-5-wrong-client.json" > /dev/null &&
    grep -q 'authorize 401 invalid_client' "$artifacts/s6-5-requests.log"; } || fail "a wrong client id was not refused (s6-5-wrong-client.json)"
bs_import --client-id 4711 > /dev/null   # the right one again for the next checks
pass "a user who may not see the whole school is refused before any pupil is read (app-import-beste-eingeschraenkt.png); a wrong client id is refused by the sign-in"

# --- 6. The client id from school.env -------------------------------------------------------

log "S6 check 6: the client id of school.env"
vm_root server "bootc usr-overlay > /dev/null 2>&1 || true; cp /usr/share/goldfish/school.env /root/school.env.orig &&
    printf '\nBESTE_SCHULE_CLIENT_ID=4712\n' >> /usr/share/goldfish/school.env" ||
    fail "school.env could not be changed for the check (bootc usr-overlay)"
bs_scenario '{"clients": ["4712"], "year": 2}'
bs_app "" app-import-beste-config.png
jq -e '.client_id_shown == false and .beste.counts.pupils == 8' "$artifacts/s6-report-app-import-beste-config.json" > /dev/null ||
    fail "with the client id in school.env the app asks for one or the sign-in failed (app-import-beste-config.png)"
bs_import > "$artifacts/s6-6-status.json"
jq -e '.status == {"client_id": "4712", "from_config": true}' "$artifacts/s6-6-status.json" > /dev/null ||
    fail "the client id of school.env does not win over the entered one (s6-6-status.json)"
vm_root server "cp /root/school.env.orig /usr/share/goldfish/school.env"
pass "with BESTE_SCHULE_CLIENT_ID in school.env the app does not ask (app-import-beste-config.png) and signs in with that client although another one was entered before"

# --- 7. Tokens and sensitive fields ---------------------------------------------------------

log "S6 check 7: no token and no sensitive field kept"
vm_root server "systemctl stop goldfish-test-beste-schule; cp $bs_dir/tokens.txt /root/bs-tokens.txt; wc -l < /root/bs-tokens.txt" > "$work/s6-tokens"
[ "$(cat "$work/s6-tokens")" -ge 10 ] || fail "the stand-in issued too few tokens for this check"
# The journal is searched as text (its files may be compressed), of every boot.
vm_root server "{ journalctl --no-pager -o cat; ps axww -o args; } > /root/bs-journal.txt
    grep -rlF -D skip --exclude-dir=journal -f /root/bs-tokens.txt /var/lib/goldfish-server /var/log /etc /tmp /var/tmp /run /home /root/bs-journal.txt 2> /dev/null || true" > "$artifacts/s6-7-tokens-found.txt"
[ -s "$artifacts/s6-7-tokens-found.txt" ] && fail "a token is on the server's disk, in its journal or process list (s6-7-tokens-found.txt)"
# The markers reach the VM encoded: this command line is itself logged (sudo), after the journal was read.
vm_root server "base64 -d > /root/bs-markers.txt <<< $(printf '%s\n' '+49 170 5550' 'Nachteilsausgleich-Marker' | base64 -w0)
    grep -rlF -D skip --exclude-dir=journal -f /root/bs-markers.txt /var/lib/goldfish-server /var/log /etc /tmp /var/tmp /run /home /root/bs-journal.txt 2> /dev/null || true" > "$artifacts/s6-7-sensitive-found.txt"
[ -s "$artifacts/s6-7-sensitive-found.txt" ] && fail "a phone number or a tag of the source is on the server (s6-7-sensitive-found.txt)"
vm_root server "rm -f /root/bs-tokens.txt /root/bs-journal.txt /root/bs-markers.txt /etc/goldfish/beste-schule-url /etc/pki/ca-trust/source/anchors/goldfish-test-beste-schule.pem; update-ca-trust"
pass "none of the $(cat "$work/s6-tokens") tokens the stand-in issued is on the server's disk (state, /etc, /var/log, /tmp, /run, home folders), in its journal or process list; no phone number and no tag of the pupils was kept"
