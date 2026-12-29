# shellcheck shell=bash disable=SC2015,SC2086,SC2154 # sourced by in-container.sh: pass, fail, peer, prop, schule, bus, out, src, libexec
# Checks of stage 2 of the classroom management in the container: power,
# internet block, drive lock, signs ("Melden"), Wake-on-LAN, what schule
# cannot do, the pupil's menu and the app Klassenraum. Sourced by
# in-container.sh after the checks of stage 1; uses stage2-setup.sh's
# test network (10.77.0.2 local, 198.51.100.2 "internet").

net="$src/classroom/tests/stage2-net.py"
policy=goldfish-classroom-nointernet
shell_probe=/tmp/goldfish-shell-probe.json
power_log=/tmp/goldfish-test-power.log
reach() { python3 "$net" reach "$1" 8080; }
# Local and internet addresses, IPv6 too if the kernel has it.
reach_all() {
    local v6=""
    [ "$ipv6" = yes ] && v6=" / $(reach fd77::2) / $(reach 2001:db8:77::2)"
    echo "$(reach 10.77.0.2) / $(reach 198.51.100.2)$v6"
}
all_ok="ok / ok"
[ "$ipv6" = yes ] && all_ok="ok / ok / ok / ok"
blocked_re='^ok / [A-Za-z]+Error[^/]*$'
[ "$ipv6" = yes ] && blocked_re='^ok / [A-Za-z]+Error[^/]* / ok / [A-Za-z]+Error'

# The value of KEY in the last "state" message in OUT/NAME.txt.
last_state() { # name key
    python3 - "$out/$1.txt" "$2" <<'PY'
import json, sys
states = [json.loads(l) for l in open(sys.argv[1]) if l.startswith("{") and '"type": "state"' in l]
print(json.dumps(states[-1].get(sys.argv[2]) if states else None))
PY
}
# Waits up to SECONDS until the Python CONDITION holds for the shell probe's
# report p (what the pupil's taskbar shows).
shell_shows() { # seconds condition
    for _ in $(seq $(($1 * 2))); do
        python3 -c "import json, sys; p = json.load(open('$shell_probe')); sys.exit(0 if ($2) else 1)" 2> /dev/null && return 0
        sleep 0.5
    done
    cp "$shell_probe" "$out/shell-probe-last.json" 2> /dev/null || true
    return 1
}
runtime_disabled() { firewall-cmd --policy $policy --query-disable 2>&1; }
permanent_disabled() { firewall-cmd --permanent --policy $policy --query-disable 2>&1; }

echo "== stage 2: what a device reports"
peer s2-state wait:3
macs=$(last_state s2-state macs)
if [ "$macs" = '["52:54:00:12:34:56"]' ] && [ "$(last_state s2-state internet)" = false ] &&
    [ "$(last_state s2-state drives)" = false ] && [ "$(last_state s2-state localsend)" = false ] &&
    [ "$(last_state s2-state sign)" = '""' ] &&
    [ "$(last_state s2-state room)" = '"r204"' ] && [ "$(last_state s2-state seat)" = '"07"' ]; then
    pass "the state has internet, drives, localsend, sign, room, seat and the wired MAC address ($macs)"
else
    fail "the state lacks the stage 2 fields ($out/s2-state.txt)"
fi

echo "== power"
rm -f $power_log
peer s2-reboot 'send:{"cmd":"power","action":"reboot"}' wait:2
peer s2-poweroff 'send:{"cmd":"power","action":"poweroff"}' wait:2
peer s2-halt 'send:{"cmd":"power","action":"halt"}' wait:2
if [ "$(cat $power_log 2>&1)" = "start reboot.target --job-mode=replace-irreversibly --no-block
start poweroff.target --job-mode=replace-irreversibly --no-block" ] && grep -q '"type": "power", "action": "reboot"' "$out/s2-reboot.txt"; then
    pass "power: reboot and poweroff start their target past logind's inhibitors after the answer; an unknown action does nothing"
else
    fail "power: $(cat $power_log 2>&1) ($out/s2-reboot.txt)"
fi

echo "== internet block"
before=$(reach_all)
held=/tmp/goldfish-test-held
python3 "$net" hold 198.51.100.2 8080 $held &
holder=$!
for _ in $(seq 20); do [ "$(cat $held 2> /dev/null)" = open ] && break; sleep 0.2; done
peer s2-block 'send:{"cmd":"internet","on":true}' wait:4
echo try > $held
wait $holder || true
blocked=$(reach_all)
echo "before: $before; blocked: $blocked; open connection: $(cat $held)" | tee "$out/s2-internet.txt"
if [ "$before" = "$all_ok" ] && [[ "$blocked" =~ $blocked_re ]] &&
    [ "$(prop InternetBlocked)" = "b true" ] && [ "$(last_state s2-block internet)" = true ] &&
    [ "$(cat $held)" != alive ]; then
    pass "block: local networks reachable, the internet rejected (IPv6 too: $ipv6), the open connection ended; InternetBlocked and the state say so"
else
    fail "block: $(cat "$out/s2-internet.txt"); InternetBlocked $(prop InternetBlocked)"
fi
if [ "$(runtime_disabled)" = no ] && [ "$(permanent_disabled)" = yes ] && [ -z "$(ls /etc/firewalld/policies)" ]; then
    pass "block: only in firewalld's runtime configuration (the permanent policy stays disabled, /etc/firewalld/policies empty)"
else
    fail "block: runtime $(runtime_disabled), permanent $(permanent_disabled), $(ls /etc/firewalld/policies)"
fi
firewall-cmd -q --reload
sleep 5
[ "$(runtime_disabled)" = no ] && [ "$(prop InternetBlocked)" = "b true" ] &&
    pass "block: after a reload of firewalld the service puts the block back" ||
    fail "block after a reload: runtime $(runtime_disabled) (daemon.log)"

echo "== web filter"
id webfiltertest > /dev/null 2>&1 || useradd -m webfiltertest
if python3 -B "$src/classroom/tests/lifted-test.py" > "$out/lifted-test.txt" 2>&1; then
    pass "app: what is lifted while a device is away stays lifted, a colleague's lock stays ($out/lifted-test.txt)"
else
    fail "app: lifted while away: $(tail -n 5 "$out/lifted-test.txt") ($out/lifted-test.txt)"
fi
if unshare --mount python3 "$src/classroom/tests/webfilter-test.py" webfiltertest > "$out/webfilter-test.txt" 2>&1; then
    pass "web filter: the settings, the service, only the school's programs, Firefox without the extension ($out/webfilter-test.txt)"
else
    fail "web filter: $(grep -v '^ok' "$out/webfilter-test.txt" | tail -n 5) ($out/webfilter-test.txt)"
fi
webfilter() { curl -s --noproxy '*' --max-time 5 "http://127.0.0.1:910/state?applied=0&categories=ai,games"; }
off=$(webfilter)
peer s2-webfilter 'send:{"cmd":"webfilter","on":true,"settings":{"mode":"block","categories":["ai"],"block":["example.org","no website"]}}' wait:3
on=$(webfilter)
[[ "$off" = *'"mode": "off"'* ]] && [[ "$on" = *'"mode": "block", "categories": ["ai"], "block": ["example.org"], "allow": []'* ]] &&
    [ "$(prop WebfilterOn)" = "b true" ] && [ "$(last_state s2-webfilter webfilter)" = true ] &&
    pass "web filter: switched on by the teacher; the extension gets what is blocked; WebfilterOn and the state say so" ||
    fail "web filter: before $off, after $on, WebfilterOn $(prop WebfilterOn) ($out/s2-webfilter.txt)"
shell_shows 6 "[b['text'] for b in p['blocks']] == ['Internet gesperrt', 'Webfilter an']" &&
    pass "web filter: the pupil sees \"Webfilter an\" in Quick Settings" || fail "web filter in Quick Settings: $(cat $shell_probe)"
peer s2-webfilter-off 'send:{"cmd":"webfilter","on":false}' wait:3
[[ "$(webfilter)" = *'"mode": "off"'* ]] && [ "$(prop WebfilterOn)" = "b false" ] && [ "$(last_state s2-webfilter-off webfilter)" = false ] &&
    pass "web filter: off again" || fail "web filter off: $(webfilter), WebfilterOn $(prop WebfilterOn)"

echo "== the pupil's menu (classroom indicator)"
peer s2-menu wait:3 &
viewer=$!
sleep 1.5
if shell_shows 6 "p['indicator'] and 'Fernansicht aktiv' in p['indicator'] and [b['text'] for b in p['blocks']] == ['Internet gesperrt'] and p['blocks'][0]['icon'] == 'network-offline-symbolic' and p['blocks_placed'] and p['block_icons'] == ['network-offline-symbolic']"; then
    touch /tmp/goldfish-shell-probe-open
    if shell_shows 4 "p['open'] and [i['text'] for i in p['menu']][:1] == ['Melden'] and \
        [i['text'] for i in p['menu']][1:] == ['Frage', 'Daumen hoch', 'Daumen runter', 'Fertig', 'Pause', 'Bitte langsamer', 'Bitte schneller'] and \
        all(i['icon'].startswith('io.github.wi_wissen.GoldfishOS.Classroom-sign-') for i in p['menu'][1:])"; then
        pass "connected: \"Fernansicht aktiv\" opens a menu with \"Melden\" and the seven signs and their icons; the block is a white icon among the system indicators and the row \"Internet gesperrt\" with the same icon in Quick Settings"
    else
        fail "the indicator's menu: $(cat $shell_probe)"
    fi
    rm -f /tmp/goldfish-shell-probe-open
else
    fail "the indicator while connected: $(cat $shell_probe)"
fi
wait $viewer || true
shell_shows 6 "p['indicator'] is None and [b['text'] for b in p['blocks']] == ['Internet gesperrt'] and p['blocks'][0]['icon'] == 'network-offline-symbolic' and p['block_icons'] == ['network-offline-symbolic']" &&
    pass "not connected, internet still blocked: the icon and the row \"Internet gesperrt\" with the same icon in Quick Settings stay" ||
    fail "the block indicator without a connection: $(cat $shell_probe)"

echo "== what schule cannot do"
refused=$(schule bash -c "busctl set-property $bus InternetBlocked b false 2>&1; busctl set-property $bus DrivesLocked b true 2>&1
    busctl call $bus Power s poweroff 2>&1; busctl call $bus SetSign s bogus 2>&1
    firewall-cmd --policy $policy --add-disable 2>&1; $libexec/goldfish-classroom-link < /dev/null 2>&1
    python3 $probe socket 2>&1" || true)
echo "$refused" > "$out/s2-schule.txt"
if [ "$(grep -c "Access denied" <<< "$refused")" -ge 3 ] && grep -q "No sign 'bogus'" <<< "$refused" &&
    grep -q "must run as root" <<< "$refused" && grep -q "socket answer: \(closed\|refused\)" <<< "$refused" &&
    [ "$(runtime_disabled)" = no ] && [ "$(prop DrivesLocked)" = "b false" ]; then
    pass "schule cannot lift the block (D-Bus, firewall-cmd), lock the drives, call anything but SetSign, use the link or the control socket"
else
    fail "schule got further than it may ($out/s2-schule.txt; firewall $(runtime_disabled))"
fi

echo "== unblock"
peer s2-unblock 'send:{"cmd":"internet","on":false}' wait:4
after=$(reach_all)
[ "$after" = "$all_ok" ] && [ "$(prop InternetBlocked)" = "b false" ] && [ "$(runtime_disabled)" = yes ] &&
    pass "unblock: everything reachable again" || fail "unblock: $after, $(prop InternetBlocked), runtime $(runtime_disabled)"

echo "== drive lock"
peer s2-drives 'send:{"cmd":"drives","on":true}' wait:2
locked="$(prop DrivesLocked) $(prop LocalSendBlocked) $(last_state s2-drives drives) $(last_state s2-drives localsend)"
peer s2-drives-off 'send:{"cmd":"drives","on":false}' wait:2
[ "$locked" = "b true b false true false" ] && [ "$(prop DrivesLocked)" = "b false" ] && [ "$(last_state s2-drives-off drives)" = false ] &&
    pass "drives: DrivesLocked follows the controlling device (\"Meine Dateien\" reacts to it, see the netdrives check); LocalSend stays open" ||
    fail "drives: locked (DrivesLocked, LocalSendBlocked, state) $locked, then $(prop DrivesLocked)"

echo "== LocalSend block"
# LocalSend's port 53317 on this device and on another one (the test
# network's local address); 8080 there stays reachable.
(python3 "$net" serve 53317 > /dev/null 2>&1 &)
(ip netns exec net python3 "$net" serve 53317 > /dev/null 2>&1 &)
sleep 1
ls_policies="goldfish-classroom-nolocalsend-in goldfish-classroom-nolocalsend-out"
ls_runtime() { for p in $ls_policies; do firewall-cmd --policy $p --query-disable 2>&1; done | tr '\n' ' ' | sed 's/ $//'; }
ls_permanent() { for p in $ls_policies; do firewall-cmd --permanent --policy $p --query-disable 2>&1; done | tr '\n' ' ' | sed 's/ $//'; }
ls_reach() { echo "in $(ip netns exec net python3 "$net" reach 10.77.0.1 53317) / out $(python3 "$net" reach 10.77.0.2 53317) / other $(python3 "$net" reach 10.77.0.2 8080)"; }
ls_before=$(ls_reach)
peer s2-localsend 'send:{"cmd":"localsend","on":true}' wait:3
ls_blocked=$(ls_reach)
ls_state="LocalSendBlocked $(prop LocalSendBlocked), DrivesLocked $(prop DrivesLocked), state $(last_state s2-localsend localsend), runtime disabled: $(ls_runtime), permanent disabled: $(ls_permanent)"
firewall-cmd -q --reload
sleep 5
ls_reloaded="$(ls_runtime) / $(ls_reach)"
peer s2-localsend-off 'send:{"cmd":"localsend","on":false}' wait:3
ls_after=$(ls_reach)
echo "before: $ls_before; blocked: $ls_blocked ($ls_state); after a reload: $ls_reloaded; unblocked: $ls_after, LocalSendBlocked $(prop LocalSendBlocked), runtime disabled: $(ls_runtime)" |
    tee "$out/s2-localsend.txt"
ls_ok="in ok / out ok / other ok"
if [ "$ls_before" = "$ls_ok" ] && [[ "$ls_blocked" =~ ^in\ [A-Za-z]+Error.*/\ out\ [A-Za-z]+Error.*/\ other\ ok$ ]] &&
    [ "$ls_state" = "LocalSendBlocked b true, DrivesLocked b false, state true, runtime disabled: no no, permanent disabled: yes yes" ] &&
    [[ "$ls_reloaded" =~ ^no\ no\ /\ in\ [A-Za-z]+Error.*/\ out\ [A-Za-z]+Error.*/\ other\ ok$ ]] &&
    [ "$ls_after" = "$ls_ok" ] && [ "$(prop LocalSendBlocked)" = "b false" ] && [ "$(ls_runtime)" = "yes yes" ] &&
    [ "$(last_state s2-localsend-off localsend)" = false ]; then
    pass "localsend: port 53317 rejected in both directions (other local ports reachable), network drives untouched, only at runtime, put back after a reload of firewalld; open again afterwards"
else
    fail "localsend: $(cat "$out/s2-localsend.txt")"
fi
# Only one of the two policies: without the outgoing one (firewalld does
# not know it) the block is not reported as on and the incoming one is
# switched off again.
mv /usr/lib/firewalld/policies/goldfish-classroom-nolocalsend-out.xml /tmp/
firewall-cmd -q --reload
sleep 3
peer s2-localsend-half 'send:{"cmd":"localsend","on":true}' wait:4
ls_half="state localsend $(last_state s2-localsend-half localsend), LocalSendBlocked $(prop LocalSendBlocked), in disabled: $(firewall-cmd --policy goldfish-classroom-nolocalsend-in --query-disable 2>&1)"
peer s2-localsend-half-off 'send:{"cmd":"localsend","on":false}' wait:3
mv /tmp/goldfish-classroom-nolocalsend-out.xml /usr/lib/firewalld/policies/
firewall-cmd -q --reload
sleep 3
echo "$ls_half" | tee "$out/s2-localsend-half.txt"
[ "$ls_half" = "state localsend false, LocalSendBlocked b false, in disabled: yes" ] && [ "$(ls_runtime)" = "yes yes" ] &&
    pass "localsend: with only one policy applied (no policy out) the device does not report the block as on; no half block stays" ||
    fail "localsend with one policy: $ls_half; afterwards $(ls_runtime)"
pkill -f "stage2-net.py serve 53317" || true
# "Meine Dateien" with a configuration of its own: it follows DrivesLocked
# and refuses to sign in while it is true.
nd_conf=$(mktemp)
echo '{"version": 1, "services": [{"name": "Test", "drives": [{"name": "Tausch", "url": "smb://10.77.0.2/tausch"}]}]}' > "$nd_conf"
chmod 0644 "$nd_conf"
sed "s#^CONFIG = .*#CONFIG = \"$nd_conf\"#" "$src/netdrives/goldfish-netdrives" > /tmp/goldfish-netdrives-test
chmod 0755 /tmp/goldfish-netdrives-test
(schule env WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals LANG=de_DE.UTF-8 python3 "$src/classroom/tests/netdrives-lock.py" \
    /tmp/goldfish-netdrives-test > "$out/s2-netdrives.txt" 2>&1 &)
sleep 4
peer s2-drives-nd 'send:{"cmd":"drives","on":true}' wait:4
peer s2-drives-nd-off 'send:{"cmd":"drives","on":false}' wait:3
sleep 1
pkill -f netdrives-lock.py || true
if grep -q "drives locked by the classroom management" "$out/s2-netdrives.txt" &&
    grep -q "refused: Die Laufwerke sind gerade gesperrt." "$out/s2-netdrives.txt" &&
    grep -q "inputs off: True; reason above: Die Laufwerke sind gerade gesperrt." "$out/s2-netdrives.txt" &&
    grep -q "drives unlocked" "$out/s2-netdrives.txt"; then
    pass "\"Meine Dateien\": locked by the classroom management its inputs are off with the reason above them, signing in is refused (\"Die Laufwerke sind gerade gesperrt.\"); unlocked again"
else
    fail "\"Meine Dateien\" and the lock: $out/s2-netdrives.txt"
fi

echo "== signs"
peer s2-signs wait:2 wait:6 'send:{"cmd":"clear-sign"}' wait:2 &
viewer=$!
sleep 1.5
raised=$(schule busctl call $bus SetSign s question 2>&1; sleep 2; schule busctl call $bus SetSign s "done" 2>&1)
sleep 1
sign_now=$(prop Sign)
root_try=$(busctl call $bus SetSign s faster 2>&1 || true)
touch /tmp/goldfish-shell-probe-open
shell_shows 4 "any(i['text'] == 'Fertig' and i['ornament'] == 2 for i in p['menu'])" && menu_check=yes || menu_check=no
cp $shell_probe "$out/s2-signs-menu.json"
rm -f /tmp/goldfish-shell-probe-open
wait $viewer || true
sleep 1
ages=$(python3 - "$out/s2-signs.txt" <<'PY'
import json, sys
states = [json.loads(l) for l in open(sys.argv[1]) if '"type": "state"' in l]
print(" ".join(f"{s['sign'] or '-'}:{s['sign_age']}" for s in states))
PY
)
echo "raised: $raised; property: $sign_now; root: $root_try; states: $ages" > "$out/s2-signs-summary.txt"
if [ -z "$raised" ] && [ "$sign_now" = 's "done"' ] && grep -q "Only the shared account\|Access denied" <<< "$root_try" &&
    [ "$menu_check" = yes ] && grep -q "question:0" <<< "$ages" && grep -q "done:[2-9]" <<< "$ages" &&
    [ "$(last_state s2-signs sign)" = '""' ]; then
    pass "signs: schule raises and changes a sign (it keeps its age, so its place), the menu checks it, root cannot, the controlling device takes it away ($ages)"
else
    fail "signs: $(cat "$out/s2-signs-summary.txt")"
fi
no_viewer=$(schule busctl call $bus SetSign s question 2>&1 || true)
grep -q "No controlling device" <<< "$no_viewer" && [ "$(prop Sign)" = 's ""' ] &&
    pass "signs: without a connected controlling device a sign is refused" || fail "signs without a viewer: $no_viewer"

echo "== Wake-on-LAN and the app"
# A device the teacher PC knows from before, now off: r204-09.
install -d -m 0700 /var/lib/goldfish-classroom
python3 -c 'import json, time; print(json.dumps({"version": 1, "devices": {"r204-09": {"room": "r204", "seat": "09",
    "macs": ["52:54:00:00:00:09"], "seen": int(time.time())}}}))' > /var/lib/goldfish-classroom/devices.json
(ip netns exec net python3 "$net" wol-listen 9 40 > "$out/s2-wol.txt" 2>&1 &)
printf '%s\n' 'echo r204-lehrer > /proc/sys/kernel/hostname' \
    "exec env GOLDFISH_CLASSROOM_TEST_STATE=/tmp/app-state2.json python3 $src/classroom/tests/app-stage2.py" > /tmp/app2.sh
XDG_RUNTIME_DIR=/run/user/1000 WAYLAND_DISPLAY=wayland-0 unshare --uts sh /tmp/app2.sh > "$out/s2-app.txt" 2> "$out/s2-app.log" || true
step() { grep "^STEP $1 " "$out/s2-app.txt" | head -n 1 | cut -d ' ' -f 3-; }
check_step() { # step condition text
    if python3 -c "import json, sys; s = json.loads(sys.argv[1]); sys.exit(0 if ($2) else 1)" "$(step "$1")" 2> /dev/null; then
        pass "app: $3"
    else
        fail "app: $3: $(step "$1") ($out/s2-app.txt, $out/s2-app.log)"
    fi
}
check_step absent "s['devices']['r204-09']['connection'] == 'gone' and s['devices']['r204-09']['can_wake'] and s['devices']['r204-07']['connection'] == 'connected'" \
    "the device known from before (r204-09) has a tile \"Ausgeschaltet oder nicht im Netz\" that can be switched on"
magic=$(python3 -c 'print("ff" * 6 + "525400000009" * 16)')
grep -q "\"bytes\": \"$magic\"" "$out/s2-wol.txt" &&
    pass "Wake-on-LAN: the magic packet for 52:54:00:00:00:09 arrives in the network ($(grep -c "$magic" "$out/s2-wol.txt") packets)" ||
    fail "Wake-on-LAN: no magic packet for 52:54:00:00:00:09 ($out/s2-wol.txt)"
known=$(python3 -c 'import json; print(sorted(json.load(open("/var/lib/goldfish-classroom/devices.json"))["devices"]["r204-07"]["macs"]))' 2>&1)
[ "$known" = "['52:54:00:12:34:56']" ] && [ "$(stat -c %a /var/lib/goldfish-classroom/devices.json)" = 600 ] &&
    pass "the helper keeps r204-07's MAC address in /var/lib/goldfish-classroom/devices.json (root, 0600)" ||
    fail "known devices: $known"
check_step blocked "s['switch_internet'] and s['switch_drives'] and s['devices']['r204-07']['internet'] and s['devices']['r204-07']['drives']" \
    "the room's switches Internet and Laufwerke block r204-07"
check_step rejoined "s['devices']['r204-07']['internet'] and any(t.lower().startswith('r204-07: internet') for t in s['toasts'])" \
    "r204-07 came back without the block (restart of its service, block gone): the app blocked it again with a message"
check_step sign "s['devices']['r204-07']['sign'] == 'question' and s['devices']['r204-07']['sign_order'] == 1" \
    "the sign of r204-07 shows on its tile as 1."
check_step cleared "s['devices']['r204-07']['sign'] == '' and not s['switch_internet'] and not s['devices']['r204-07']['internet'] and not s['devices']['r204-07']['drives']" \
    "the sign removed from the app; switches off: block and lock lifted"
grep -q "start poweroff.target" $power_log &&
    pass "app: \"Alle ausschalten\" after the confirmation switched r204-07 off (systemctl stub)" ||
    fail "app: no poweroff after the confirmation ($power_log)"
[ "$(runtime_disabled)" = yes ] || { firewall-cmd -q --policy $policy --add-disable; fail "the block was still on after the app"; }
