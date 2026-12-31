#!/usr/bin/env bash
# Tests "only released printers" without a VM: a device (a published image
# with the branch laid over it, see .github/test-reset/Containerfile) and
# another one in the same network, a laptop, that pretends to be a printer.
#
#   container-test.sh [IMAGE]      as root, with Docker
#
# Takes about a minute. It shows what a device finds and which queues it has.
# Printing itself, and GTK's print dialog, are in the VM test (check 27).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
base=${1:-ghcr.io/wi-wissen/goldfish-os:testing}
image=goldfish-reset-test
network=goldfish-printers-$$
device=${network}-device
laptop=${network}-laptop

finish() {
    result=$?
    [ "$result" -eq 0 ] || docker exec "$device" journalctl --no-pager -o short-monotonic -u goldfish-printers -u goldfish-printer-filter -u avahi-daemon 2> /dev/null | tail -n 30 || true
    docker rm --force "$device" "$laptop" > /dev/null 2>&1 || true
    docker network rm "$network" > /dev/null 2>&1 || true
    exit "$result"
}
trap finish EXIT
pass() { echo "PASS: $*"; }
fail() {
    echo "FAIL: $*" >&2
    exit 1
}
on_device() { docker exec -i "$device" bash -c "$1"; }
on_laptop() { docker exec "$laptop" bash -c "$1"; }

docker build --quiet --build-arg "BASE=$base" --tag "$image" --file "$repo/.github/test-reset/Containerfile" "$repo" > /dev/null
docker network create "$network" > /dev/null
for name in "$device" "$laptop"; do
    docker run --detach --name "$name" --privileged --network "$network" --tmpfs /run:exec --tmpfs /tmp \
        --volume "$repo:/repo:ro" "$image" bash /repo/.github/test-reset/start.sh > /dev/null
done
wait_started() { # container
    for _ in $(seq 60); do
        case "$(docker exec "$1" systemctl is-system-running 2> /dev/null || true)" in running | degraded) return 0 ;; esac
        sleep 1
    done
    fail "$1 did not start"
}
wait_started "$device"
wait_started "$laptop"
on_device 'useradd admin 2> /dev/null'    # an installed device has one

# What the device hears, as print dialogs do: CUPS' library (lpstat -e) and
# Avahi. The packets come while it listens.
listen() { # prints the names it finds
    on_device 'rm -f /tmp/ipp /tmp/room
        timeout 7 avahi-browse -p _ipp._tcp > /tmp/ipp 2> /dev/null & timeout 7 avahi-browse -p _goldfish-classroom._tcp > /tmp/room 2> /dev/null &
        wait || true' &
    sleep 2
    for kind in plain case query fragments classroom; do
        on_laptop "python3 /repo/.github/test-printers/mdns-printer.py $kind"
        sleep 0.3
    done
    wait $!
    on_device '{ cat /tmp/ipp /tmp/room | cut -d ";" -f 4; LC_ALL=C timeout 8 lpstat -e; } | sort -u | tr "\n" " "'
}
settings() { # package
    local since
    since=$(on_device 'date +%s')
    on_device 'cat > /tmp/package; /usr/libexec/goldfish/goldfish-apply-setup - < /tmp/package' <<< "$1" > /dev/null
    for _ in $(seq 30); do
        on_device "journalctl -o cat -u goldfish-printers.service --since=@${since} | grep -q -E '^Room |^No rooms|lists no printers'" && return 0
        sleep 1
    done
    fail "goldfish-printers.service did not finish"
}

docker exec --detach "$laptop" avahi-publish-service "Office printer" _ipp._tcp 631 rp=ipp/print ty=Fake pdl=image/urf,application/pdf URF=W8 UUID=1 adminurl=http://x
sleep 1
found=$(listen)
echo "found: $found"
for name in 'Office\\032printer' Office_printer plain case fragments classroom; do
    [[ " $found" == *" ${name//\\\\/\\} "* ]] || fail "without the switch the device does not find ${name} (nothing to test)"
done
[ "$(on_device 'systemctl is-active cups-browsed.service goldfish-printer-filter.service || true' | tr '\n' ' ')" = "active inactive " ] || fail "wrong services without the switch"
pass "without the switch printers in the network are found, also new ones"

settings '{"rooms": {"version": 1, "only_released_printers": true}}'
found=$(listen)
echo "found: $found"
[ "$found" = "classroom " ] || fail "with the switch and an empty list the device finds: $found"
[ -z "$(on_device 'LC_ALL=C lpstat -v 2> /dev/null')" ] || fail "there is a print queue"
[ "$(on_device 'systemctl is-active cups-browsed.service goldfish-printer-filter.service || true' | tr '\n' ' ')" = "inactive active " ] || fail "wrong services with the switch"
pass "with the switch and an empty list no printer of the network appears; the classroom management still finds devices"

on_device '/usr/libexec/goldfish/goldfish-apply-setup --find-printers' | tee /dev/stderr |
    python3 -c 'import json, re, sys
found = {p["title"]: p for p in json.load(sys.stdin)}
p = found["Office printer"]
assert re.fullmatch(r"ipp://[0-9.]+/ipp/print", p["uri"]) and p["model"] == "Fake", p' || fail "the search does not find the printer"
pass "the search of the school server finds printers although they are filtered"

docker restart "$device" > /dev/null
wait_started "$device"
found=$(listen)
echo "found: $found"
[ "$found" = "classroom " ] || fail "after a restart the device finds: $found"
on_device 'firewall-cmd --reload' > /dev/null
on_device 'iptables -t mangle -S INPUT' | grep -c GOLDFISH-PRINTERS | grep -qx 1 || fail "a reload of the firewall removed the filter"
pass "the switch holds after a restart and a reload of the firewall"

on_device '/usr/libexec/goldfish/goldfish-apply-setup --reset rooms' > /dev/null
for _ in $(seq 30); do [ "$(on_device 'systemctl is-active goldfish-printer-filter.service || true')" = active ] || break; sleep 1; done
found=$(listen)
echo "found: $found"
[[ $found == *"Office_printer "* ]] || fail "after switching it off the device does not find the printer"
on_device 'iptables -t mangle -S' | grep GOLDFISH && fail "rules of the filter are left"
pass "switched off again, printers are found again"
echo "All checks passed."
