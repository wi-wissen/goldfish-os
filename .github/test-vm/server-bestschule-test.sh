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
#      group is created with its folder and keeps beste.schule's id; a group
#      made before (Chor, from the CSV import) is taken by its exact name
#   3. Chor and chor are two groups with the folders "Chor" and "chor_";
#      a member of each reaches its own folder through Samba, not the other
#   4. the same school year again: class 5b renamed to 5c at beste.schule
#      (same id) is renamed here and keeps its folder's content, a changed
#      last name, a pupil who left is locked
#   5. a new school year (every group has a new id): the old groups of
#      beste.schule are listed with their sizes and löschen proposed; 5a is
#      kept all the same and becomes "5a alt" with its files, the new 5a has
#      the plain name and an empty folder; the others are deleted, their
#      folders leave gruppen/ and their names are free
#   6. an access token that expires during the download is refreshed once;
#      a refused refresh ends with an error and changes nothing
#   7. a user who does not see the whole school is refused before any pupil
#      is read; a wrong client id is refused by beste.schule
#   8. the client id of school.env wins over the one entered in the app, and
#      the app does not ask then
#   9. no token and no sensitive field (phone numbers, tags) on the server's
#      disk, in its journal or in the process list; the helper runs as root

bs_url=https://beste-schule.test:8443
bs_dir=/root/bs-standin
bs_scenario() { vm_root server "printf '%s' '$1' > $bs_dir/scenario.json"; }
bs_import() { vm_root server "python3 /root/bs-drive.py import $*"; }
bs_log() { vm_root server "cat $bs_dir/requests.log"; }
bs_log_clear() { vm_root server ": > $bs_dir/requests.log"; }
accounts_json() { admin '{"command": "accounts"}'; }
dir_of() { accounts_json | jq -r --arg n "$1" '.groups[] | select(.name == $n) | .dir'; }
group_id() { accounts_json | jq -r --arg n "$1" '.groups[] | select(.name == $n) | .id'; }
gdir=/var/srv/goldfish/gruppen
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
    # With a preview the dialog then scrolls to its end: nothing may be out of reach.
    if vm_root server "jq -e .beste /root/s6-report.json" > /dev/null 2>&1; then
        for _ in $(seq 15); do vm_root server "jq -e .scroll /root/s6-report.json" > /dev/null 2>&1 && break; sleep 2; done
        sleep 1
        screenshot server "${2%.png}-unten.png"
        site_shot server "${2%.png}-unten"
    fi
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
jq -e '.client_id_shown == true and .beste.counts == {"pupils": 9, "teachers": 3, "classes": 3, "groups": 7}
       and .import_preview.new == 12 and .import_preview.changed == 0 and .groups.new == 9
       and .groups.folders == [{"name": "11BIO1", "dir": "11BIO1_"}, {"name": "chor", "dir": "chor_"}]' "$report" > /dev/null ||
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
pass "the app asks for the Client-ID (app-import-beste-anmelden.png), signs in with PKCE through the loopback address of its root helper (uid 0), reads all 3 pages of the pupils and shows the preview: 12 new, 3 classes, 7 groups, and that the groups chor and 11BIO1 get the folders chor_ and 11BIO1_ (app-import-beste-vorschau.png); nothing changed before Übernehmen"

# --- 2. The import --------------------------------------------------------------------------

log "S6 check 2: the import creates classes, groups and accounts"
bs_log_clear
chor_before=$(group_id Chor)
bs_import --apply keep > "$artifacts/s6-2-import.json"
jq -e '.poll.state == "done" and (.apply.result.new | length) == 12' "$artifacts/s6-2-import.json" > /dev/null ||
    fail "the import from the stand-in did not create 12 accounts (s6-2-import.json)"
accounts_json > "$artifacts/s6-2-accounts.json"
jq -e '[.groups[] | select(.source == "beste.schule") | {(.name): .kind}] | add ==
       {"5a": "class", "5b": "class", "6a": "class", "5EN1": "group", "6LA": "group", "Chor": "group", "Schülerzeitung": "group",
        "11bio1": "group", "11BIO1": "group", "chor": "group"}' "$artifacts/s6-2-accounts.json" > /dev/null ||
    fail "the meta groups are not the classes and the others not the groups (s6-2-accounts.json)"
jq -e '[.groups[] | select(.source == "beste.schule") | .external_id | test("^[0-9]+$")] | all and length == 10' \
    "$artifacts/s6-2-accounts.json" > /dev/null || fail "a group does not keep the id of beste.schule (s6-2-accounts.json)"
# Chor was there from the CSV import (S4 check 10, no id): taken by its exact name, it now has the id.
{ [ -n "$chor_before" ] && [ "$(group_id Chor)" = "$chor_before" ]; } || fail "the group Chor of the CSV import was not taken by its name (s6-2-accounts.json)"
jq -e '.accounts[] | select(.username == "paul.abend" and .external_id == "student:101" and .source == "beste.schule"
       and .class == "5a" and (.groups | sort) == ["5EN1", "5a", "Chor"] and .role == "pupil" and .password == "first")' \
    "$artifacts/s6-2-accounts.json" > /dev/null || fail "paul.abend is not a Schüler:in of 5a with 5EN1 and Chor and beste.schule's id (s6-2-accounts.json)"
jq -e '.accounts[] | select(.username == "clara.kuehn" and .role == "teacher" and .external_id == "teacher:9001"
       and (.groups | sort) == ["5EN1", "5a", "Chor"])' "$artifacts/s6-2-accounts.json" > /dev/null ||
    fail "clara.kuehn is not a Lehrer:in of 5a, 5EN1 and Chor (s6-2-accounts.json)"
for g in 5a 5b Schülerzeitung 11bio1 11BIO1 Chor chor; do
    vm_root server "test -d '$gdir/$(dir_of "$g")'" || fail "the group folder of ${g} is missing"
done
pass "import from beste.schule: 9 Schüler:innen and 3 Lehrer:innen with first passwords and beste.schule's id; 5a, 5b, 6a (meta groups) are classes, the seven others groups, each with beste.schule's id and its own folder; Chor of the CSV import was taken by its name (s6-2-*.json)"

# --- 3. Chor and chor -----------------------------------------------------------------------

log "S6 check 3: Chor and chor are two groups with two folders"
# Chor was there (its folder keeps its name, the later chor gets the underscore); 11bio1 and
# 11BIO1 came together (the lower-case one keeps the plain name).
{ [ "$(dir_of Chor)" = "Chor" ] && [ "$(dir_of chor)" = "chor_" ] && [ "$(dir_of 11bio1)" = "11bio1" ] && [ "$(dir_of 11BIO1)" = "11BIO1_" ]; } ||
    fail "the folders of Chor, chor, 11bio1, 11BIO1 are not Chor, chor_, 11bio1, 11BIO1_ (s6-2-accounts.json)"
vm_root server "ls -1 $gdir" > "$artifacts/s6-3-folders.txt"
{ grep -qx 'Chor' "$artifacts/s6-3-folders.txt" && grep -qx 'chor_' "$artifacts/s6-3-folders.txt"; } || fail "gruppen/ has no folders Chor and chor_ (s6-3-folders.txt)"
[ "$(sort -f "$artifacts/s6-3-folders.txt" | uniq -di | wc -l)" = 0 ] || fail "two group folders differ by case only (s6-3-folders.txt)"
# paul.abend is in Chor, ella.dorn in chor: each signs in with the first password and sets an own
# one, as Meine Dateien does on the device (then Samba knows the account).
own_paul="Paul$(openssl rand -hex 4)x" own_ella="Ella$(openssl rand -hex 4)x"
firsts=$(admin '{"command": "password_list"}')
for who in paul.abend:"$own_paul" ella.dorn:"$own_ella"; do
    first_pw=$(jq -r --arg u "${who%%:*}" '.rows[] | select(.username == $u) | .password' <<< "$firsts")
    answers=$(helper "$(jq -nc --arg u "${who%%:*}" --arg p "$first_pw" '{command: "signin", username: $u, password: $p}')
$(jq -nc --arg p "${who#*:}" '{command: "set_password", new_password: $p}')")
    [ "$(sed -n 2p <<< "$answers" | jq -r .result)" = ok ] || fail "${who%%:*} cannot set an own password after the first sign-in"
done
vm_root server "echo gross > '$gdir/Chor/hier-ist-Chor.txt'; echo klein > '$gdir/chor_/hier-ist-chor.txt'"
share_gross=$(share_of Chor) share_klein=$(share_of chor)
{ [ -n "$share_klein" ] && [ "${share_gross,,}" != "${share_klein,,}" ]; } || fail "Chor and chor have one share name ignoring case (${share_gross}, ${share_klein})"
for _ in $(seq 20); do smb_reads ella.dorn "$own_ella" "$share_klein" && break; sleep 3; done
smb paul.abend "$own_paul" "$share_gross" "ls" > "$artifacts/s6-3-smb-Chor.txt" || true
smb ella.dorn "$own_ella" "$share_klein" "ls" > "$artifacts/s6-3-smb-chor.txt" || true
{ grep -q 'hier-ist-Chor.txt' "$artifacts/s6-3-smb-Chor.txt" && ! grep -q 'hier-ist-chor.txt' "$artifacts/s6-3-smb-Chor.txt"; } ||
    fail "paul.abend (group Chor) does not see the folder Chor through Samba (s6-3-smb-Chor.txt)"
{ grep -q 'hier-ist-chor.txt' "$artifacts/s6-3-smb-chor.txt" && ! grep -q 'hier-ist-Chor.txt' "$artifacts/s6-3-smb-chor.txt"; } ||
    fail "ella.dorn (group chor) does not see the folder chor_ through Samba (s6-3-smb-chor.txt)"
smb_reads paul.abend "$own_paul" "$share_klein" && fail "paul.abend (group Chor) reads the folder of chor"
smb_reads ella.dorn "$own_ella" "$share_gross" && fail "ella.dorn (group chor) reads the folder of Chor"
server_app gruppen app-gruppen-chor.png
server_app_stop
pass "Chor and chor (also 11bio1 and 11BIO1) are two groups; their folders are Chor and chor_ (unique ignoring case: the folder that was there keeps its name, of two new ones the lower-case one; app-gruppen-chor.png); through Samba the member of Chor sees only Chor's file and the member of chor only chor's, and neither may open the other's share (s6-3-*.txt)"

# --- 4. The same school year again ------------------------------------------------------------

log "S6 check 4: a class renamed at beste.schule, a changed name, a pupil who left"
vm_root server "echo heft > '$gdir/5b/heft.txt'"
id_5b=$(group_id 5b)
bs_scenario '{"clients": ["4711"], "year": 1, "changed": true}'
bs_app "" app-import-beste-umbenannt.png
report="$artifacts/s6-report-app-import-beste-umbenannt.json"
jq -e '.import_preview.new == 0 and .import_preview.missing == 1 and .preview_items.missing[0].username == "noah.gans"
       and ([.preview_items.changed[].username]) == ["lina.becker"] and .groups.new == 0 and (.groups.missing | length) == 0
       and ([.groups.changed[] | [.name, .changes[0]]]) == [["5c", "Name 5b → 5c"]]' "$report" > /dev/null ||
    fail "the preview does not show the renamed class as one changed group, the changed name and the pupil who left ($(basename "$report"), app-import-beste-umbenannt.png)"
bs_import --apply lock > "$artifacts/s6-4-import.json"
jq -e '.apply.result.locked == ["noah.gans"]' "$artifacts/s6-4-import.json" > /dev/null || fail "the pupil who left was not locked (s6-4-import.json)"
accounts_json > "$artifacts/s6-4-accounts.json"
jq -e --arg id "$id_5b" '(.accounts[] | select(.username == "lina.becker") | .last_name == "Becker-Ross")
       and (.accounts[] | select(.username == "mats.claasen") | .class == "5c")
       and (.accounts[] | select(.username == "noah.gans") | .locked)
       and ([.groups[] | select(.name == "5b")] | length) == 0
       and (.groups[] | select(.name == "5c") | .kind == "class" and .id == $id and .dir == "5c")' "$artifacts/s6-4-accounts.json" > /dev/null ||
    fail "after the import: 5b is not the same group under the name 5c, a username changed or noah.gans is not locked (s6-4-accounts.json)"
vm_root server "test -f '$gdir/5c/heft.txt' && ! test -e '$gdir/5b'" || fail "the folder of 5b was not renamed to 5c with its content"
pass "5b renamed to 5c at beste.schule (same id): one changed group in the preview (app-import-beste-umbenannt.png), the same group here under the new name, its folder renamed with its file, its members unchanged; lina.becker keeps her username, noah.gans is locked"

# --- 5. A new school year ---------------------------------------------------------------------

log "S6 check 5: a new school year: old groups deleted, or kept as <name> alt"
vm_root server "head -c 3000000 /dev/zero > '$gdir/5a/alt.bin'; echo alt > '$gdir/6a/alt.txt'"
admin '{"command": "usage", "rescan": true}' > /dev/null
id_5a=$(group_id 5a)
others=$(accounts_json | jq '[.groups[] | select(.source != "beste.schule")] | length')
# Every group has a new id; the classes are 5a, 5b, 6a again (no 5c). In a window as a 1366×768 screen leaves it.
bs_scenario '{"clients": ["4711"], "year": 2}'
bs_app "" app-import-beste-neues-jahr.png "--window-size 1366x720"
report="$artifacts/s6-report-app-import-beste-neues-jahr.json"
jq -e '.scroll.upper > .scroll.page and .scroll.value + .scroll.page == .scroll.upper' "$report" > /dev/null ||
    fail "the preview of the new school year does not scroll to its end ($(basename "$report"), app-import-beste-neues-jahr-unten.png)"
jq -e '.groups.new == 10 and (.groups.missing | length) == 10
       and (.groups.missing[0] | .name == "5a" and .bytes >= 3000000 and (.subtitle | test("MB")))
       and ([.groups.missing[] | select(.choice != "delete")] | length) == 0
       and ([.groups.missing[].name] | index("7a") | not)' "$report" > /dev/null ||
    fail "the preview of the new school year does not list the 10 old groups of beste.schule (and no other group) with their sizes and löschen proposed ($(basename "$report"), app-import-beste-neues-jahr.png)"
bs_import --apply keep --keep-group 5a > "$artifacts/s6-5-import.json"
jq -e '(.apply.result.deleted_groups | length) == 9 and (.poll.preview.missing_groups[] | select(.name == "5a") | .kept_name == "5a alt")
       and (.poll.preview.missing_groups[] | select(.name == "5c") | has("kept_name") | not)' \
    "$artifacts/s6-5-import.json" > /dev/null || fail "the 9 other old groups were not deleted, or the kept 5a is not announced as 5a alt (s6-5-import.json)"
accounts_json > "$artifacts/s6-5-accounts.json"
jq -e --arg id "$id_5a" --argjson others "$others" '([.groups[] | select(.source == "beste.schule")] | length) == 11
       and ([.groups[] | select(.source != "beste.schule")] | length) == $others
       and (.groups[] | select(.id == $id) | .name == "5a alt" and .dir == "5a alt")
       and ([.groups[] | select(.name == "5a")] | length == 1 and .[0].dir == "5a" and .[0].id != $id)
       and ([.groups[] | select(.name == "6a" or .name == "Chor" or .name == "chor" or .name == "11BIO1")] | map(.dir) | sort) == ["11BIO1_", "6a", "Chor_", "chor"]
       and (.accounts[] | select(.username == "paul.abend") | (.groups | sort) == ["5EN1", "5a", "Chor"])' "$artifacts/s6-5-accounts.json" > /dev/null ||
    fail "after the new school year: the kept 5a is not 5a alt beside a new 5a, a group made here was touched, or a deleted group's name was not free (s6-5-accounts.json)"
vm_root server "ls -1 $gdir; echo --; ls -1 /var/srv/goldfish/geloescht | wc -l; test -f '$gdir/5a alt/alt.bin'; echo kept=\$?; ls -A '$gdir/5a' | wc -l; ls -A '$gdir/6a' | wc -l" > "$artifacts/s6-5-folders.txt"
{ grep -qx 'kept=0' "$artifacts/s6-5-folders.txt" && [ "$(tail -n 2 "$artifacts/s6-5-folders.txt" | tr '\n' ' ')" = "0 0 " ] &&
    [ "$(sed -n '/^--$/{n;p}' "$artifacts/s6-5-folders.txt")" = 9 ]; } ||
    fail "the kept 5a did not take its files to 5a alt, a new folder is not empty or the deleted folders are not in geloescht/ (s6-5-folders.txt)"
server_app gruppen app-gruppen-neues-jahr.png
server_app_stop
pass "new school year (every group has a new id): the preview lists the 10 old groups of beste.schule with their sizes and löschen proposed, and no group made here (app-import-beste-neues-jahr.png, scrolled to its end in app-import-beste-neues-jahr-unten.png); the 5a kept all the same is now 5a alt with its files, the new 5a has the plain name and an empty folder; the 9 deleted groups left gruppen/ (kept in geloescht/ for 30 days); chor and Chor, new together, have the folders chor and Chor_ (app-gruppen-neues-jahr.png, s6-5-*)"

# --- 6. Expired token -----------------------------------------------------------------------

log "S6 check 6: an expired access token"
bs_scenario '{"clients": ["4711"], "year": 2, "expire_after": 3}'
bs_log_clear
bs_import > "$artifacts/s6-6-refresh.json"
bs_log > "$artifacts/s6-6-requests.log"
{ jq -e '.poll.state == "done" and .poll.refreshed >= 1 and .poll.counts.pupils == 9' "$artifacts/s6-6-refresh.json" > /dev/null &&
    grep -q ' 401$' "$artifacts/s6-6-requests.log" && grep -q 'refresh_token 200' "$artifacts/s6-6-requests.log"; } ||
    fail "an access token that expired during the download was not refreshed (s6-6-*.json, s6-6-requests.log)"
bs_scenario '{"clients": ["4711"], "year": 2, "expire_after": 3, "refresh": false}'
count=$(accounts_json | jq '.accounts | length')
bs_import --apply keep > "$artifacts/s6-6-refused.json"
jq -e '.poll.error == "Die Anmeldung bei beste.schule ist abgelaufen." and (has("apply") | not)' "$artifacts/s6-6-refused.json" > /dev/null ||
    fail "a refused refresh does not end with 'Die Anmeldung bei beste.schule ist abgelaufen.' (s6-6-refused.json)"
[ "$(accounts_json | jq '.accounts | length')" = "$count" ] || fail "a failed download changed accounts"
pass "an access token that expired during the download is refreshed once and the download completes; a refused refresh ends with 'Die Anmeldung bei beste.schule ist abgelaufen.' and changes nothing"

# --- 7. Not allowed to see everything, wrong client -----------------------------------------

log "S6 check 7: a user who does not see the whole school; a wrong client id"
bs_scenario '{"clients": ["4711"], "year": 2, "role": "teacher"}'
bs_log_clear
bs_app "" app-import-beste-eingeschraenkt.png
jq -e '.beste_error | test("sieht nicht alle Klassen")' "$artifacts/s6-report-app-import-beste-eingeschraenkt.json" > /dev/null ||
    fail "a user who does not see the whole school was not refused (app-import-beste-eingeschraenkt.png)"
bs_log > "$artifacts/s6-7-requests.log"
grep -q '/api/students' "$artifacts/s6-7-requests.log" && fail "pupils were read for a user who does not see the whole school (s6-7-requests.log)"
bs_scenario '{"clients": ["4711"], "year": 2}'
bs_import --client-id 999 > "$artifacts/s6-7-wrong-client.json"
bs_log > "$artifacts/s6-7-requests.log"
{ jq -e '.browser == "authorize answered 401"' "$artifacts/s6-7-wrong-client.json" > /dev/null &&
    grep -q 'authorize 401 invalid_client' "$artifacts/s6-7-requests.log"; } || fail "a wrong client id was not refused (s6-7-wrong-client.json)"
bs_import --client-id 4711 > /dev/null   # the right one again for the next checks
pass "a user who may not see the whole school is refused before any pupil is read (app-import-beste-eingeschraenkt.png); a wrong client id is refused by the sign-in"

# --- 8. The client id from school.env -------------------------------------------------------

log "S6 check 8: the client id of school.env"
vm_root server "bootc usr-overlay > /dev/null 2>&1 || true; cp /usr/share/goldfish/school.env /root/school.env.orig &&
    printf '\nBESTE_SCHULE_CLIENT_ID=4712\n' >> /usr/share/goldfish/school.env" ||
    fail "school.env could not be changed for the check (bootc usr-overlay)"
bs_scenario '{"clients": ["4712"], "year": 2}'
bs_app "" app-import-beste-config.png
jq -e '.client_id_shown == false and .beste.counts.pupils == 9' "$artifacts/s6-report-app-import-beste-config.json" > /dev/null ||
    fail "with the client id in school.env the app asks for one or the sign-in failed (app-import-beste-config.png)"
bs_import > "$artifacts/s6-8-status.json"
jq -e '.status == {"client_id": "4712", "from_config": true}' "$artifacts/s6-8-status.json" > /dev/null ||
    fail "the client id of school.env does not win over the entered one (s6-8-status.json)"
vm_root server "cp /root/school.env.orig /usr/share/goldfish/school.env"
pass "with BESTE_SCHULE_CLIENT_ID in school.env the app does not ask (app-import-beste-config.png) and signs in with that client although another one was entered before"

# --- 9. Tokens and sensitive fields ---------------------------------------------------------

log "S6 check 9: no token and no sensitive field kept"
vm_root server "systemctl stop goldfish-test-beste-schule; cp $bs_dir/tokens.txt /root/bs-tokens.txt; wc -l < /root/bs-tokens.txt" > "$work/s6-tokens"
[ "$(cat "$work/s6-tokens")" -ge 10 ] || fail "the stand-in issued too few tokens for this check"
# The journal is searched as text (its files may be compressed), of every boot.
vm_root server "{ journalctl --no-pager -o cat; ps axww -o args; } > /root/bs-journal.txt
    grep -rlF -D skip --exclude-dir=journal -f /root/bs-tokens.txt /var/lib/goldfish-server /var/log /etc /tmp /var/tmp /run /home /root/bs-journal.txt 2> /dev/null || true" > "$artifacts/s6-9-tokens-found.txt"
[ -s "$artifacts/s6-9-tokens-found.txt" ] && fail "a token is on the server's disk, in its journal or process list (s6-9-tokens-found.txt)"
# The markers reach the VM encoded: this command line is itself logged (sudo), after the journal was read.
vm_root server "base64 -d > /root/bs-markers.txt <<< $(printf '%s\n' '+49 170 5550' 'Nachteilsausgleich-Marker' | base64 -w0)
    grep -rlF -D skip --exclude-dir=journal -f /root/bs-markers.txt /var/lib/goldfish-server /var/log /etc /tmp /var/tmp /run /home /root/bs-journal.txt 2> /dev/null || true" > "$artifacts/s6-9-sensitive-found.txt"
[ -s "$artifacts/s6-9-sensitive-found.txt" ] && fail "a phone number or a tag of the source is on the server (s6-9-sensitive-found.txt)"
vm_root server "rm -f /root/bs-tokens.txt /root/bs-journal.txt /root/bs-markers.txt /etc/goldfish/beste-schule-url /etc/pki/ca-trust/source/anchors/goldfish-test-beste-schule.pem; update-ca-trust"
pass "none of the $(cat "$work/s6-tokens") tokens the stand-in issued is on the server's disk (state, /etc, /var/log, /tmp, /run, home folders), in its journal or process list; no phone number and no tag of the pupils was kept"
