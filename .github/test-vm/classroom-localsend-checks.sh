# shellcheck shell=bash disable=SC2154 # artifacts, here, ip, name: set by classroom-show-test.sh
# VM check of the block "Netzlaufwerke und LocalSend" of the classroom
# management (docs/SPEC.md, classroom/goldfish_classroom_controls.py): the
# network drive block also blocks LocalSend. Sourced by
# classroom-show-test.sh (check 13, and alone through
# classroom-localsend-test.sh), with its three VMs on one network: the
# teacher PC r12-01 (exempt: no pupil side runs there) plays the other
# LocalSend device (localsend-probe.py peer), r12-02 (pupil1) runs LocalSend
# in schule's session. The app Klassenraum on the teacher PC switches the
# block for the room.
#
#   13a without the block: an announcement of the other device gets an
#       answer from pupil1's LocalSend, its API answers the other device,
#       and what pupil1 sends to port 53317 arrives there
#   13b with the block (the room's switch): both parts on, on both pupil
#       devices, the app shows it; the running LocalSend was ended; started
#       again, it neither answers nor reaches the other device; the teacher
#       PC has no LocalSend block; Quick Settings name the block
#   13c after a reload and after a restart of firewalld the block is back
#   13d switched off: everything as in 13a with LocalSend started again

ls_app=org.localsend.localsend_app
ls_policies="goldfish-classroom-nolocalsend-in goldfish-classroom-nolocalsend-out"

# What of pupil1 reached the peer (its JSON lines in FILE): "http" (a
# register request), "tcp" (any connection), "udp-answer" (a UDP answer to
# the announcement), "udp-announce" (an announcement); "nothing".
ls_seen() { # FILE
    python3 -c 'import json, sys
seen = set()
for line in open(sys.argv[1]):
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if e.get("from") == sys.argv[2]:
        kind = e["kind"]
        if kind == "udp":
            kind = "udp-answer" if e.get("announce") is False else "udp-announce"
        seen.add(kind)
print(" ".join(sorted(seen)) or "nothing")' "$1" "${ip[pupil1]}"
}
ls_running() { as_schule pupil1 "flatpak ps --columns=application" 2> /dev/null | grep -qx "$ls_app"; }
ls_start() {
    as_schule pupil1 "flatpak kill ${ls_app}" > /dev/null 2>&1 || true
    for _ in $(seq 20); do ls_running || break; sleep 1; done
    stop_unit pupil1 goldfish-test-localsend
    in_session pupil1 goldfish-test-localsend flatpak run "$ls_app" --hidden
}
# LocalSend's API on pupil1, asked from the teacher PC (as another device does).
ls_info() { vm_ssh teacher "python3 -I /tmp/localsend-probe.py info /tmp/ls-client.pem /tmp/ls-client.key ${ip[pupil1]}" 2> /dev/null; }
# The other device (teacher PC) for SECONDS, with or without announcing;
# prints what of pupil1 reached it (ls_seen).
ls_peer() { # SECONDS [announce] ARTIFACT
    vm_root teacher "timeout $(($1 + 10)) python3 -I /tmp/localsend-probe.py peer $1 ${2:-}" > "$artifacts/$3" 2>&1 || true
    ls_seen "$artifacts/$3"
}
ls_wait_api() { # SECONDS
    local deadline=$((SECONDS + $1))
    until ls_info > /dev/null; do
        [ $SECONDS -lt "$deadline" ] || return 1
        sleep 3
    done
}
# What pupil1 sends to the teacher PC's port 53317 while the peer listens.
ls_outgoing() { # ARTIFACT
    # A unit of its own: a process left behind by the SSH session would be ended with it.
    vm_root teacher "rm -f /tmp/ls-out.json; systemctl reset-failed goldfish-test-ls-peer 2> /dev/null
        systemd-run --quiet --collect --unit=goldfish-test-ls-peer --property=StandardOutput=file:/tmp/ls-out.json \
            --property=StandardError=file:/tmp/ls-out.json python3 -I /tmp/localsend-probe.py peer 12"
    sleep 2
    vm_ssh pupil1 "python3 -I /tmp/localsend-probe.py poke ${ip[teacher]}" > "$artifacts/$1-poke.txt" 2>&1 || true
    sleep 12
    vm_root teacher "cat /tmp/ls-out.json" > "$artifacts/$1" 2>&1 || true
    ls_seen "$artifacts/$1"
}
ls_policies_on() { # VM: "no no" while both policies are enabled at runtime
    vm_root "$1" "for p in ${ls_policies}; do firewall-cmd --policy \$p --query-disable; done" 2> /dev/null | tr '\n' ' ' | sed 's/ $//'
}

log "check 13: the block Netzlaufwerke und LocalSend"
for vm in teacher pupil1; do
    vm_ssh "$vm" "cat > /tmp/localsend-probe.py" < "$here/localsend-probe.py"
done
[ -f "$work/ls-client.pem" ] ||
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=goldfish-test" \
        -keyout "$work/ls-client.key" -out "$work/ls-client.pem" 2> /dev/null
vm_ssh teacher "cat > /tmp/ls-client.pem" < "$work/ls-client.pem"
vm_ssh teacher "umask 077; cat > /tmp/ls-client.key" < "$work/ls-client.key"
# The apps are not installed in this test: LocalSend from Flathub on pupil1.
vm_root pupil1 "flatpak install --system --noninteractive -y flathub ${ls_app}" > "$artifacts/13-install.txt" 2>&1 ||
    fail "check 13: LocalSend could not be installed on r12-02 (13-install.txt)"

# --- 13a: without the block
ok=yes
note() { [ "$ok" != yes ] || ok=$1; }
ls_start
ls_wait_api 120 || note "LocalSend's API on r12-02 does not answer the other device"
ls_info > "$artifacts/13a-info.json" 2>&1 || true
answered=$(ls_peer 15 announce 13a-peer.json)
[[ "$answered" == *http* || "$answered" == *udp-answer* ]] || note "r12-02's LocalSend did not answer the announcement (${answered}, 13a-peer.json)"
outgoing=$(ls_outgoing 13a-outgoing.json)
[[ "$outgoing" == *tcp* && "$outgoing" == *udp* ]] || note "what r12-02 sends to port 53317 did not arrive (${outgoing}, 13a-outgoing.json)"
if [ "$ok" = yes ]; then
    pass "check 13a: without the block r12-02's LocalSend answers the other device's announcement (${answered}) and its API; what r12-02 sends to port 53317 arrives (${outgoing})"
else
    fail "check 13a: ${ok}"
fi

# --- 13b: with the block
ok=yes
app_cmd "switch drives on"
for vm in pupil1 pupil2; do
    wait_prop "$vm" DrivesLocked "b true" 20 || note "DrivesLocked is not true on ${name[$vm]}"
    wait_prop "$vm" LocalSendBlocked "b true" 20 || note "LocalSendBlocked is not true on ${name[$vm]}"
    [ "$(ls_policies_on "$vm")" = "no no" ] || note "the LocalSend policies are not enabled on ${name[$vm]}: $(ls_policies_on "$vm")"
done
app_state 20 "all(s['devices'][n]['drives'] for n in ('r12-02', 'r12-03'))" 13b-app.json ||
    note "the app does not show the block on both devices (13b-app.json)"
[ "$(ls_policies_on teacher)" = "yes yes" ] || note "the teacher PC has a LocalSend block: $(ls_policies_on teacher)"
for _ in $(seq 20); do ls_running || break; sleep 1; done
ls_running && note "LocalSend still runs on r12-02 with the block on"
vm_root pupil1 "journalctl -b --no-pager -o cat -u goldfish-classroomd.service | grep -E 'LocalSend|network drives'" > "$artifacts/13b-journal.txt" 2>&1 || true
monitor pupil1 "sendkey meta_l-s"
sleep 2
screenshot pupil1 13b-quick-settings.png
monitor pupil1 "sendkey esc"
# The menu at the bottom right, inverted and enlarged: OCR does not read
# its light text on the dark menu over the wallpaper.
python3 -c 'import sys
from PIL import Image, ImageOps
im = Image.open(sys.argv[1]).convert("L")
w, h = im.size
part = ImageOps.invert(im.crop((w * 3 // 4, h // 2, w, h - 60)))
part.resize((part.width * 2, part.height * 2)).save(sys.argv[2])' "$artifacts/13b-quick-settings.png" "$artifacts/13b-quick-settings-menu.png"
ocr_has 13b-quick-settings-menu.png "Netzlaufwerke und LocalSend gesperrt" || note "Quick Settings on r12-02 do not name the block (13b-quick-settings.png)"
screenshot teacher 13b-teacher-app.png
# Started again while the block is on: it runs, but nothing gets through.
ls_start
sleep 20
ls_running || note "LocalSend did not start again on r12-02 (it may, it just does not get through)"
ls_info > "$artifacts/13b-info.txt" 2>&1 && note "LocalSend's API on r12-02 answers the other device with the block on (13b-info.txt)"
answered=$(ls_peer 15 announce 13b-peer.json)
[ "$answered" = nothing ] || note "r12-02 answered the announcement with the block on (${answered}, 13b-peer.json)"
outgoing=$(ls_outgoing 13b-outgoing.json)
[ "$outgoing" = nothing ] || note "what r12-02 sends to port 53317 arrived with the block on (${outgoing}, 13b-outgoing.json)"
if [ "$ok" = yes ]; then
    pass "check 13b: the room's switch Netzlaufwerke und LocalSend: both parts on, on both devices and in the app; the teacher PC stays exempt; the running LocalSend was ended; started again it is not reachable (announcement, API) and reaches nobody on port 53317 (TCP, multicast); Quick Settings name the block (13b-quick-settings.png, 13b-teacher-app.png)"
else
    fail "check 13b: ${ok}"
fi

# --- 13c: firewalld reloaded while the block is on
ok=yes
vm_root pupil1 "firewall-cmd -q --reload" || note "firewalld did not reload on r12-02"
sleep 6
[ "$(ls_policies_on pupil1)" = "no no" ] || note "after a reload the LocalSend policies are $(ls_policies_on pupil1)"
[ "$(prop pupil1 LocalSendBlocked)" = "b true" ] || note "LocalSendBlocked is $(prop pupil1 LocalSendBlocked) after the reload"
ls_info > "$artifacts/13c-info.txt" 2>&1 && note "LocalSend's API answers after the reload (13c-info.txt)"
vm_root pupil1 "systemctl restart firewalld.service" || note "firewalld did not restart on r12-02"
sleep 8
[ "$(ls_policies_on pupil1)" = "no no" ] || note "after a restart of firewalld the LocalSend policies are $(ls_policies_on pupil1)"
[ "$(prop pupil1 LocalSendBlocked)" = "b true" ] || note "LocalSendBlocked is $(prop pupil1 LocalSendBlocked) after the restart of firewalld"
ls_info > "$artifacts/13c-info-restart.txt" 2>&1 && note "LocalSend's API answers after the restart of firewalld (13c-info-restart.txt)"
if [ "$ok" = yes ]; then
    pass "check 13c: after a reload and after a restart of firewalld on r12-02 the LocalSend block is back"
else
    fail "check 13c: ${ok}"
fi

# --- 13d: switched off
ok=yes
app_cmd "switch drives off"
for vm in pupil1 pupil2; do
    wait_prop "$vm" LocalSendBlocked "b false" 20 || note "LocalSendBlocked is still true on ${name[$vm]}"
    wait_prop "$vm" DrivesLocked "b false" 20 || note "DrivesLocked is still true on ${name[$vm]}"
    [ "$(ls_policies_on "$vm")" = "yes yes" ] || note "the LocalSend policies are $(ls_policies_on "$vm") on ${name[$vm]}"
done
ls_start
ls_wait_api 120 || note "LocalSend's API does not answer after the block"
answered=$(ls_peer 15 announce 13d-peer.json)
[[ "$answered" == *http* || "$answered" == *udp-answer* ]] || note "r12-02's LocalSend did not answer the announcement after the block (${answered}, 13d-peer.json)"
outgoing=$(ls_outgoing 13d-outgoing.json)
[[ "$outgoing" == *tcp* && "$outgoing" == *udp* ]] || note "what r12-02 sends to port 53317 does not arrive after the block (${outgoing}, 13d-outgoing.json)"
stop_unit pupil1 goldfish-test-localsend
as_schule pupil1 "flatpak kill ${ls_app}" > /dev/null 2>&1 || true
if [ "$ok" = yes ]; then
    pass "check 13d: switched off, LocalSend starts again on r12-02, answers the announcement (${answered}) and its API, and reaches the other device (${outgoing})"
else
    fail "check 13d: ${ok}"
fi
