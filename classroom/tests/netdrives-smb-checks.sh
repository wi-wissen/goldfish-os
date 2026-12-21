# shellcheck shell=bash disable=SC2015,SC2154 # sourced by in-container.sh: pass, fail, peer, prop, schule, out, src
# "Meine Dateien" and the drive lock against a real SMB server
# (netdrives-smb.py): Samba with two shares on one host, a double unmount,
# a file kept open during the lock, signing in again after the unlock.
# Sourced by in-container.sh after the other checks.

echo "== drive lock with a real SMB server (netdrives-smb.py, about a minute)"
install -d -m 0755 /srv/smb
id anna > /dev/null 2>&1 || useradd -M -s /sbin/nologin anna
install -d -m 0770 -o anna /srv/smb/anna /srv/smb/tausch
cat > /etc/samba/smb-test.conf << 'EOF'
[global]
    workgroup = SCHULE
    server role = standalone server
    interfaces = lo
    bind interfaces only = yes
    disable spoolss = yes
    load printers = no
    log file = /out/smbd.log
[anna$]
    path = /srv/smb/anna
    valid users = anna
    read only = no
[tausch]
    path = /srv/smb/tausch
    valid users = anna
    read only = no
EOF
printf 'secret\nsecret\n' | smbpasswd -c /etc/samba/smb-test.conf -s -a anna > /dev/null
smbd -D -s /etc/samba/smb-test.conf
sleep 2
nd_smb_conf=$(mktemp)
echo '{"version": 1, "services": [{"name": "Schule", "drives": [{"name": "{user}", "url": "smb://127.0.0.1/{user}$"},
    {"name": "LOPS", "url": "smb://127.0.0.1/tausch"}]}]}' > "$nd_smb_conf"
chmod 0644 "$nd_smb_conf"
sed "s#^CONFIG = .*#CONFIG = \"$nd_smb_conf\"#" "$src/netdrives/goldfish-netdrives" > /tmp/goldfish-netdrives-smb
chmod 0755 /tmp/goldfish-netdrives-smb
(schule env WAYLAND_DISPLAY=wayland-0 GDK_DEBUG=no-portals LANG=de_DE.UTF-8 timeout 240 python3 \
    "$src/classroom/tests/netdrives-smb.py" /tmp/goldfish-netdrives-smb > "$out/nd-smb.txt" 2> "$out/nd-smb.log" &)
for _ in $(seq 120); do grep -q "^STEP open " "$out/nd-smb.txt" 2> /dev/null && break; sleep 1; done
peer nd-smb-lock 'send:{"cmd":"drives","on":true}' wait:10
for _ in $(seq 30); do grep -q "^STEP locked " "$out/nd-smb.txt" && break; sleep 1; done
peer nd-smb-unlock 'send:{"cmd":"drives","on":false}' wait:2
for _ in $(seq 60); do grep -q "^STEP external " "$out/nd-smb.txt" && break; sleep 1; done
sleep 3
pkill -f netdrives-smb.py || true
pkill smbd || true
nstep() { grep "^STEP $1 " "$out/nd-smb.txt" | head -n 1 | cut -d ' ' -f 3-; }
ncheck() { # step condition text
    if python3 -c "import json, sys; s = json.loads(sys.argv[1]); sys.exit(0 if ($2) else 1)" "$(nstep "$1")" 2> /dev/null; then
        pass "Meine Dateien (SMB): $3"
    else
        fail "Meine Dateien (SMB): $3: $(nstep "$1" | cut -c 1-600) ($out/nd-smb.txt, $out/nd-smb.log)"
    fi
}
ncheck signedin "s['signed_in'] == 'anna' and len(s['mounts']) == 2 and s['files'] == ['LOPS', 'anna'] and s['named'] == [['LOPS', 'smb://anna@127.0.0.1/tausch'], ['anna', 'smb://anna@127.0.0.1/anna\$']] and not s['bookmarks']" \
    "signed in: both shares of the server mounted, Files shows each once under its name (volume monitor; the home share named \"{user}\" shows as anna), no bookmarks"
ncheck double "not s['signed_in'] and not s['alert'] and not s['mounts'] and not s['named'] and not s['files'] and not s['bookmarks'] and s['windows'] == []" \
    "signing out while a share is unmounted elsewhere (gone already) asks nothing and leaves nothing behind"
ncheck open "s['signed_in'] == 'anna' and len(s['mounts']) >= 2" "signed in again, a file on \"LOPS\" kept open"
ncheck locked "not s['alert'] and s['windows'] == [] and not s['mounts'] and not s['named'] and not s['files'] and not s['bookmarks'] and not s['signed_in'] and 'locked' in s['notifications']" \
    "locked with a file open: disconnected without any question, nothing left in Files, the notification \"Netzlaufwerke wurden getrennt\""
ncheck again "s['signed_in'] == 'anna' and len(s['mounts']) == 2 and s['files'] == ['LOPS', 'anna'] and s['named'] == [['LOPS', 'smb://anna@127.0.0.1/tausch'], ['anna', 'smb://anna@127.0.0.1/anna\$']] and not s['bookmarks'] and s['windows'] == []" \
    "after the unlock signing in works again: exactly the two shares, each once under its name in Files, nothing left over"
ncheck external "s['signed_in'] == 'anna' and len(s['mounts']) == 1 and s['files'] == ['anna'] and s['named'] == [['anna', 'smb://anna@127.0.0.1/anna\$']] and s['drives'] == ['anna']" \
    "a share unmounted from elsewhere (as in Files) leaves the menu and Files; the other stays"
# A drive named "{user}" with an awkward account name: the name is cleaned,
# never refused (the drive mounts all the same).
if LANG=de_DE.UTF-8 python3 - "$src/netdrives/goldfish-netdrives" << 'PY'
import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("netdrives", sys.argv[1])
module = importlib.util.module_from_spec(importlib.util.spec_from_loader("netdrives", loader))
loader.exec_module(module)
cases = {("{user}", "anna"): "anna", ("Home {user}", "SCHULE/a\\b\tc\x07"): "Home SCHULE a b c",
         ("{user}", "/\\\x00 "): "Netzlaufwerk", ("Ordner {user}", "\x01/"): "Ordner",
         ("{user}", "x" * 100): "x" * 64, ("Klasse 7/8", "anna"): "Klasse 7/8"}
bad = {k: module.drive_name(*k) for k, v in cases.items() if module.drive_name(*k) != v}
print(bad or "ok")
sys.exit(1 if bad else 0)
PY
then
    pass "Meine Dateien: a drive name with {user} and an awkward account name (/, \\, control characters, 100 characters) is cleaned, not refused"
else
    fail "Meine Dateien: drive names with {user} are not cleaned as expected"
fi
