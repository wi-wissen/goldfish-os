# shellcheck shell=bash
# VM checks of the update channels (docs/SPEC.md, "Update channels").
# Sourced by server-test.sh after its checks of stage S1, with its VMs,
# variables and helpers (vm_ssh, vm_root, pairing, device_status, gui,
# screenshot, site_shot, unpair_device, pass, fail, ...).
#
# State at the start and at the end: r12-01 is the school server (switch
# on, server.json without a name), r13-01 a second switched-on school server
# with the key, the device r12-02 is not paired.
#
#   C1. without a school server: the tested versions of the registry
#       (newest first, version tags with a build tag, read as admin); "updates" in device.json
#       (Device setup's changes) sets the channel, goldfish-update follows
#       that tag (its check names the switch), Device setup shows Kanal and
#       Version; a wrong channel is refused and changes nothing
#   C2. with the school server: the school's channel reaches the paired
#       device with its report and wins over its device.json; a room's
#       exception wins over the school's channel, on the device and on the
#       school server itself; a wrong channel is refused on the server;
#       the device's page shows the group read-only, the server's page Server
#       the school's channel and the room; the app Schulserver shows the
#       channel in Geräte and in the details
# shellcheck disable=SC2154 # the variables come from server-test.sh

channel_of() { vm_ssh "$1" /usr/libexec/goldfish/goldfish-update-channel; }
# Device setup on VM, maximized so that the whole page shows.
setup_shot() { # VM PAGE FILE [SITE_NAME]
    gui "$1" goldfish-test-channel "goldfish-device-setup --page $2"
    sleep 8
    echo "sendkey meta_l-up" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null
    sleep 6
    screenshot "$1" "$3"
    [ -z "${4:-}" ] || site_shot "$1" "$4"
    gui_stop "$1" goldfish-test-channel
}
device_json() { # UPDATES (empty: none)
    local updates=""
    [ -z "$1" ] || updates=", \"updates\": \"$1\""
    printf '%s\n{"device": {"version": 1, "room": "r12", "number": "02", "role": "pupil", "login": "automatic"%s}}\n' \
        "$admin_password" "$updates" | vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup -"
}
server_channels() { # JSON
    printf '%s\n' "$1" | vm_ssh server "cat > /tmp/goldfish-channels.json"
    vm_root server "/usr/libexec/goldfish/goldfish-apply-setup --server updates < /tmp/goldfish-channels.json"
}

# --- C1. Without a school server ------------------------------------------------------------

log "update channels: a device without a school server"
[ -z "$(pairing)" ] || fail "the device is paired at the start of the channel checks"
repository=$(vm_ssh device "python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_update as u; print(u.repository())'")
vm_ssh device "python3 -c 'import sys; sys.path.insert(0, \"/usr/lib/goldfish\"); import goldfish_update as u; print(\"\\n\".join(u.available_versions(u.repository())))'" \
    > "$artifacts/c1-versions.txt" 2>&1 || fail "the device (as admin) could not read the versions of ${repository} (c1-versions.txt)"
# The same rule on the runner: version tags that have a build tag too
# (tested builds, build-image.yml), newest first, at most 20.
skopeo list-tags "docker://${repository}" > "$artifacts/c1-tags.json" || fail "the runner could not list the tags of ${repository}"
jq -r '.Tags as $t | [$t[] | select(test("^[0-9]{4}\\.[0-9]{2}\\.[0-9]{2}\\.[1-9][0-9]*$")) | select(("build-" + .) as $b | any($t[]; . == $b))]
    | sort_by(split(".") | map(tonumber)) | reverse | .[:20][]' "$artifacts/c1-tags.json" > "$artifacts/c1-expected.txt"
diff <(grep . "$artifacts/c1-expected.txt") <(grep . "$artifacts/c1-versions.txt") > /dev/null ||
    fail "the version list is not the tested versions of ${repository}, newest first, at most 20 (c1-versions.txt, c1-expected.txt)"
# Any version tag will do for following a fixed version.
jq -r '[.Tags[] | select(test("^[0-9]{4}\\.[0-9]{2}\\.[0-9]{2}\\.[1-9][0-9]*$"))] | sort_by(split(".") | map(tonumber)) | reverse | .[1], .[2]' \
    "$artifacts/c1-tags.json" > "$artifacts/c1-fixed.txt"
fixed=$(sed -n 1p "$artifacts/c1-fixed.txt")
room_fixed=$(sed -n 2p "$artifacts/c1-fixed.txt")
jq -e '.channel == "stable" and .source == "device"' <<< "$(channel_of device)" > /dev/null ||
    fail "without settings the device does not follow stable: $(channel_of device)"
jq -e --arg r "${repository}:latest" '.image == $r' <<< "$(channel_of device)" > /dev/null ||
    fail "the channel stable does not follow ${repository}:latest: $(channel_of device)"
setup_shot device device device-setup-channel-stable.png channel-stable

device_json "$fixed" > "$artifacts/c1-apply.txt" 2>&1 || fail "Device setup's change to the fixed version ${fixed} failed (c1-apply.txt)"
[ "$(vm_ssh device "jq -r .updates /etc/goldfish/config/device.json")" = "$fixed" ] || fail "device.json does not hold the channel ${fixed}"
jq -e --arg v "$fixed" --arg r "${repository}:${fixed}" '.channel == $v and .source == "device" and .image == $r' \
    <<< "$(channel_of device)" > /dev/null || fail "the device does not follow ${fixed}: $(channel_of device)"
vm_root device "/usr/libexec/goldfish/goldfish-update --check-only" > "$artifacts/c1-check.txt" 2>&1 ||
    fail "the update check failed (c1-check.txt)"
grep -q "the next download switches to registry:${repository}:${fixed}" "$artifacts/c1-check.txt" ||
    fail "the update check does not switch to ${repository}:${fixed} (c1-check.txt)"
vm_ssh device "jq -e --arg v '$fixed' '.channel == \$v and .channel_source == \"device\"' /var/lib/goldfish/update-state.json" > /dev/null ||
    fail "update-state.json does not record the channel ${fixed}"
setup_shot device device device-setup-channel-fixed.png channel-fixed
device_json "nightly" > "$artifacts/c1-wrong.txt" 2>&1 && fail "the channel nightly was accepted (c1-wrong.txt)"
grep -q '"updates"' "$artifacts/c1-wrong.txt" || fail "the refusal of the channel nightly does not name the key (c1-wrong.txt)"
[ "$(vm_ssh device "jq -r .updates /etc/goldfish/config/device.json")" = "$fixed" ] || fail "a refused channel changed device.json"
pass "without a school server: ${repository} offers $(grep -c . "$artifacts/c1-versions.txt") tested versions newest first, as the runner reads its tags; device.json \"updates\": \"${fixed}\" makes goldfish-update follow ${repository}:${fixed} (its check names the switch); \"nightly\" is refused (c1-versions.txt, c1-check.txt, device-setup-channel-stable.png, device-setup-channel-fixed.png)"

# --- C2. With the school server -------------------------------------------------------------

log "update channels: set on the school server"
found=$(vm_ssh device "/usr/libexec/goldfish-server/goldfish-server-client discover 8")
address=$(jq -r '.[] | select(.name == "r12-01") | .connect' <<< "$found" | head -n 1)
[ -n "$address" ] || fail "the device does not find r12-01 for the channel checks"
printf '%s\n%s\n' "$admin_password" "$admin_password" |
    vm_ssh device "sudo -S -p '' /usr/libexec/goldfish/goldfish-apply-setup --pair-server $(printf '%q' "$address") ${server_fp}" > "$artifacts/c2-pair.txt" 2>&1 ||
    fail "pairing with r12-01 for the channel checks failed (c2-pair.txt)"

server_channels '{"updates": "nightly"}' > "$artifacts/c2-wrong.txt" 2>&1 && fail "the server accepted the channel nightly (c2-wrong.txt)"
server_channels '{"updates": "testing"}' > "$artifacts/c2-school.txt" 2>&1 || fail "the school's channel could not be set (c2-school.txt)"
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/c2-school.txt" 2>&1 || fail "the report failed (c2-school.txt)"
jq -e --arg r "${repository}:testing" '.channel == "testing" and .source == "server" and .image == $r' <<< "$(channel_of device)" > /dev/null ||
    fail "the school's channel testing did not reach the device, or its device.json won: $(channel_of device) (c2-school.txt)"
device_status | jq -e '.updates == "testing"' > /dev/null || fail "server-status.json does not hold the channel testing"

server_channels "{\"updates\": \"testing\", \"rooms\": {\"r12\": \"${room_fixed}\"}}" > "$artifacts/c2-room.txt" 2>&1 ||
    fail "the room's channel could not be set (c2-room.txt)"
# The report runs before each update check (its ExecStartPre), so the check
# already follows the new channel.
vm_root device "timeout 900 systemctl start goldfish-update-check.service" >> "$artifacts/c2-room.txt" 2>&1 || true
vm_root device "journalctl --no-pager -o cat -u goldfish-update-check.service -n 60" > "$artifacts/c2-room-check.txt" 2>&1 || true
jq -e --arg v "$room_fixed" '.channel == $v and .source == "server"' <<< "$(channel_of device)" > /dev/null ||
    fail "the exception of room r12 (${room_fixed}) did not reach the device: $(channel_of device) (c2-room-check.txt)"
vm_ssh device "jq -e --arg v '$room_fixed' '.channel == \$v and .channel_source == \"server\"' /var/lib/goldfish/update-state.json" > /dev/null ||
    fail "the update check did not follow the room's channel ${room_fixed} (c2-room-check.txt)"
jq -e --arg v "$room_fixed" '.channel == $v and .source == "school"' <<< "$(channel_of server)" > /dev/null ||
    fail "the school server r12-01 does not follow its room's channel: $(channel_of server)"
pass "with the school server: \"testing\" for the school reached the paired device with its report and won over its device.json; the exception for room r12 (${room_fixed}) reached it before its next update check and holds on r12-01 itself; \"nightly\" is refused (c2-school.txt, c2-room-check.txt, c2-wrong.txt)"

# A report carries the channel the device followed when it sent it; the new
# channel shows in Geräte from the next report on.
vm_root device "/usr/libexec/goldfish-server/goldfish-server-client report" >> "$artifacts/c2-room.txt" 2>&1 || fail "the report failed (c2-room.txt)"
setup_shot device device device-setup-channel-from-server.png channel-from-server
setup_shot server server device-setup-channel-school.png channel-school
gui server goldfish-test-app "/usr/libexec/goldfish-server/goldfish-server-app --report /root/channel-report.json"
for _ in $(seq 30); do vm_root server "test -s /root/channel-report.json" && break; sleep 2; done
sleep 3
screenshot server app-geraete-channel.png
site_shot server channel-devices
vm_root server "cat /root/channel-report.json; rm -f /root/channel-report.json" > "$artifacts/c2-app-report.json" || fail "the app wrote no report"
gui_stop server goldfish-test-app
jq -e --arg v "$room_fixed" '[.rows[] | select(.name == "r12-01" or .name == "r12-02") | .updates == $v] == [true, true]' "$artifacts/c2-app-report.json" > /dev/null ||
    fail "Geräte does not show the channel ${room_fixed} for r12-01 and r12-02 (c2-app-report.json)"
gui server goldfish-test-details "/usr/libexec/goldfish-server/goldfish-server-app --report /root/channel-details.json --details r12-02"
for _ in $(seq 30); do vm_root server "test -s /root/channel-details.json" && break; sleep 2; done
vm_root server "cat /root/channel-details.json; rm -f /root/channel-details.json" > "$artifacts/c2-app-details.json" || fail "the app wrote no details"
gui_stop server goldfish-test-details
jq -e --arg v "$room_fixed" '(.details.Kanal // .details.Channel) == $v' "$artifacts/c2-app-details.json" > /dev/null ||
    fail "the details of r12-02 do not show the channel ${room_fixed} (c2-app-details.json)"
pass "the app Schulserver shows the channel ${room_fixed} of r12-01 and r12-02 in Geräte and of r12-02 in its details (c2-app-report.json, c2-app-details.json, app-geraete-channel.png, device-setup-channel-from-server.png, device-setup-channel-school.png)"

# Back to the state of the start.
server_channels '{"updates": "stable"}' > /dev/null 2>&1 || fail "the school's channel could not be set back"
device_json stable > /dev/null 2>&1 || fail "the device's channel could not be set back"
unpair_device
