# shellcheck shell=bash disable=SC2154 # artifacts, here, name: set by classroom-show-test.sh
# VM check of the switch "Webfilter" of the classroom management
# (docs/SPEC.md, classroom/goldfish_classroom_webfilter_pupil.py). Sourced by
# classroom-show-test.sh (check 14, and alone through
# classroom-webfilter-test.sh), with its three VMs. r12-02 (pupil1) runs the
# real Firefox of Flathub with the policies of config/, which install the
# extension; the app on the teacher PC switches the filter for the room.
#
#   14a the filter off: Firefox opens an AI chat, an own program runs from
#       the home
#   14b on, with the settings of the app's dialog: the open tab shows the
#       page of the filter, another website opens; Firefox stays; an own
#       program does not start; Quick Settings name the filter
#   14c Firefox in troubleshoot mode is closed, the app says it
#   14d switched off: everything as before

wf_app=org.mozilla.firefox
wf_page=https://chatgpt.com/
wf_blocked="Blockierte Seite"
wf_running() { as_schule pupil1 "flatpak ps --columns=application" 2> /dev/null | grep -qx "$wf_app"; }
# Whether a program of schule's own runs from the home.
wf_foreign() { as_schule pupil1 "cp -f /usr/bin/true ~/goldfish-test-program && ~/goldfish-test-program && echo runs" 2>&1 | tail -n 1; }
wf_shows() { # SECONDS PATTERN ARTIFACT
    local deadline=$((SECONDS + $1))
    while :; do
        screenshot pupil1 "$3"
        ocr_has "$3" "$2" && return 0
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 3
    done
}

log "check 14: the switch Webfilter"
# The apps are not installed in this test: Firefox from Flathub on pupil1.
vm_root pupil1 "flatpak install --system --noninteractive -y flathub ${wf_app}" > "$artifacts/14-install.txt" 2>&1 ||
    fail "check 14: Firefox could not be installed on r12-02 (14-install.txt)"
# The fast tests lay the branch's classroom/ and system/ over a published
# image, whose Firefox policies may not have the extension yet.
# (vm_ssh, not vm_root: that one uses stdin for the password.)
# The image build allows the language packs of LANGUAGES by name
# (build/firefox-profile.sh); here German, which the installed Locale part has.
python3 -c 'import json, sys
data = json.load(open(sys.argv[1]))
data["policies"]["ExtensionSettings"]["langpack-de@firefox.mozilla.org"] = {"installation_mode": "allowed"}
data["policies"]["RequestedLocales"] = ["de"]
json.dump(data, sys.stdout)' "$here/../../config/firefox/policies.json" > "$work/webfilter-policies.json"
vm_ssh pupil1 "cat > /tmp/policies.json" < "$work/webfilter-policies.json"
vm_root pupil1 'f=/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json
    grep -q classroom-webfilter $f || { install -D -m 0644 /tmp/policies.json $f && restorecon -R /var/lib/flatpak/extension; }
    grep -q classroom-webfilter $f' ||
    fail "check 14: the Firefox policies could not be written"

# --- 14a: the filter off
ok=yes
note() { [ "$ok" != yes ] || ok=$1; }
[ "$(prop pupil1 WebfilterOn)" = "b false" ] || note "WebfilterOn is $(prop pupil1 WebfilterOn) at the start"
in_session pupil1 goldfish-test-webfilter flatpak run "$wf_app" "$wf_page"
sleep 45   # the first start installs the extensions
screenshot pupil1 14a-off.png
ocr_has 14a-off.png "Willkommen bei Firefox" && note "Firefox does not read its policies (14a-off.png)"
ocr_has 14a-off.png "$wf_blocked" && note "the page is blocked with the filter off (14a-off.png)"
wf_running || note "Firefox does not run"
[ "$(wf_foreign)" = runs ] || note "an own program does not run from the home with the filter off"
if [ "$ok" = yes ]; then
    pass "check 14a: the filter off: Firefox opens ${wf_page}, an own program runs from the home (14a-off.png)"
else
    fail "check 14a: ${ok}"
fi

# --- 14b: on
ok=yes
app_cmd 'webfilter-settings {"mode":"block","categories":["ai","games"],"block":["example.org"],"allow":["wikipedia.org","klexikon.zum.de","schulki.de"]}'
app_cmd "present"   # above the windows of earlier checks
app_cmd "webfilter-settings"
sleep 3
site_shot teacher classroom-webfilter
app_cmd "webfilter-close"
app_cmd "sidebar-switch webfilter on"
for vm in pupil1 pupil2; do
    wait_prop "$vm" WebfilterOn "b true" 20 || note "WebfilterOn is not true on ${name[$vm]}"
done
app_state 20 "all(s['devices'][n]['webfilter'] for n in ('r12-02', 'r12-03')) and s['sidebar']['webfilter'] == 'KI, Spiele, 1 Seite'" 14b-app.json ||
    note "the app does not show the filter on both devices (14b-app.json)"
wf_shows 30 "$wf_blocked" 14b-blocked.png || note "the open AI chat does not show the page of the filter (14b-blocked.png)"
site_shot pupil1 classroom-blocked-page
in_session pupil1 goldfish-test-webfilter-page flatpak run "$wf_app" https://de.wikipedia.org/wiki/Goldfisch
wf_shows 40 "Wikipedia|Goldfisch" 14b-open.png || note "a website that is not blocked does not open (14b-open.png)"
[ "$(wf_foreign)" != runs ] || note "an own program runs from the home with the filter on"
sleep 40   # longer than a Firefox without the extension may run
wf_running || note "Firefox was closed although its extension asks"
monitor pupil1 "sendkey meta_l-s"
sleep 2
screenshot pupil1 14b-quick-settings.png
monitor pupil1 "sendkey esc"
python3 -c 'import sys
from PIL import Image, ImageOps
im = Image.open(sys.argv[1]).convert("L")
w, h = im.size
part = ImageOps.invert(im.crop((w * 3 // 4, h // 2, w, h - 60)))
part.resize((part.width * 2, part.height * 2)).save(sys.argv[2])' "$artifacts/14b-quick-settings.png" "$artifacts/14b-quick-settings-menu.png"
ocr_has 14b-quick-settings-menu.png "Webfilter an" || note "Quick Settings on r12-02 do not name the filter (14b-quick-settings.png)"
if [ "$ok" = yes ]; then
    pass "check 14b: the room's switch Webfilter: on, on both devices and in the app; the open AI chat shows the page of the filter, Wikipedia opens, Firefox stays, an own program does not start; Quick Settings name it (14b-blocked.png, 14b-open.png, 14b-quick-settings.png)"
else
    fail "check 14b: ${ok}"
fi

# --- 14c: Firefox without the extension
ok=yes
as_schule pupil1 "flatpak kill ${wf_app}" > /dev/null 2>&1 || true
for _ in $(seq 20); do wf_running || break; sleep 1; done
stop_unit pupil1 goldfish-test-webfilter
in_session pupil1 goldfish-test-webfilter flatpak run "$wf_app" --safe-mode
sleep 15
screenshot pupil1 14c-safe-mode.png
wf_running || note "Firefox in troubleshoot mode did not start (14c-safe-mode.png)"
for _ in $(seq 30); do wf_running || break; sleep 3; done
wf_running && note "Firefox in troubleshoot mode still runs"
app_state 15 "any('r12-02' in t and 'ohne Webfilter' in t for t in s['toasts'])" 14c-app.json ||
    note "the app does not say that Firefox was closed (14c-app.json)"
if [ "$ok" = yes ]; then
    pass "check 14c: Firefox in troubleshoot mode, without the extension, is closed, and the app names the device"
else
    fail "check 14c: ${ok}"
fi

# --- 14d: switched off
ok=yes
app_cmd "sidebar-switch webfilter off"
for vm in pupil1 pupil2; do
    wait_prop "$vm" WebfilterOn "b false" 20 || note "WebfilterOn is still true on ${name[$vm]}"
done
stop_unit pupil1 goldfish-test-webfilter
in_session pupil1 goldfish-test-webfilter flatpak run "$wf_app" "$wf_page"
sleep 25
screenshot pupil1 14d-off.png
ocr_has 14d-off.png "$wf_blocked" && note "the page is still blocked (14d-off.png)"
wf_running || note "Firefox does not run"
[ "$(wf_foreign)" = runs ] || note "an own program still does not run from the home"
vm_root pupil1 "journalctl -b --no-pager -o cat -u goldfish-classroomd.service | grep webfilter" > "$artifacts/14-journal.txt" 2>&1 || true
vm_root pupil1 "ausearch -m avc -ts boot 2> /dev/null | grep -i classroom" > "$artifacts/14-avc.txt" 2>&1 || true
as_schule pupil1 "flatpak kill ${wf_app}; rm -f ~/goldfish-test-program" > /dev/null 2>&1 || true
stop_unit pupil1 goldfish-test-webfilter
if [ "$ok" = yes ]; then
    pass "check 14d: switched off, Firefox opens ${wf_page} again and an own program runs"
else
    fail "check 14d: ${ok}"
fi
