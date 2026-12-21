# shellcheck shell=bash disable=SC2154 # src, out, libexec: set by in-container.sh
# TEST ONLY: sourced by in-container.sh during the setup, before
# goldfish-classroomd starts. Prepares what the checks of stage 2
# (stage2-checks.sh) need in the container:
#   - firewalld with Goldfish's zone as default and the classroom policies
#     goldfish-classroom-nointernet and -nolocalsend-in/-out (as
#     classroom/install.sh installs them)
#   - a network namespace "net" behind a veth pair, with a local address
#     (10.77.0.2, fd77::2) and an "internet" address (198.51.100.2,
#     2001:db8:77::2), each with a small HTTP server on port 8080
#   - systemctl replaced by a stub that writes what it was asked to
#     /tmp/goldfish-test-power.log (the container has no systemd)
#   - a made-up sysfs interface with a MAC address for the daemon
#     (GOLDFISH_CLASSROOM_TEST_SYS_NET; the container's interfaces are virtual)

echo "== setup of stage 2 (firewalld, test network, systemctl stub)"
cp -r "$src"/system/usr/lib/firewalld/. /usr/lib/firewalld/
install -m 0644 "$src/classroom/system/goldfish-classroom-nointernet.xml" "$src"/classroom/system/goldfish-classroom-nolocalsend-*.xml \
    /usr/lib/firewalld/policies/
sed -i 's/^DefaultZone=.*/DefaultZone=goldfish/' /etc/firewalld/firewalld.conf
(firewalld --nofork --nopid > "$out/firewalld.log" 2>&1 &)
for _ in $(seq 30); do firewall-cmd --state > /dev/null 2>&1 && break; sleep 1; done
firewall-cmd --state

# Some kernels that run this container have no IPv6; then the checks are
# IPv4 only (the VM test checks IPv6).
ipv6=no
[ -d /proc/sys/net/ipv6 ] && ipv6=yes
ip netns add net
ip link add gf0 type veth peer name gf1
ip link set gf1 netns net
ip addr add 10.77.0.1/24 dev gf0
ip link set gf0 up
ip netns exec net sh -c 'ip link set lo up; ip addr add 10.77.0.2/24 dev gf1; ip addr add 198.51.100.2/32 dev gf1
    ip link set gf1 up'
ip route add 198.51.100.2/32 via 10.77.0.2
if [ $ipv6 = yes ]; then
    ip -6 addr add fd77::1/64 dev gf0 nodad
    ip netns exec net sh -c 'ip -6 addr add fd77::2/64 dev gf1 nodad; ip -6 addr add 2001:db8:77::2/128 dev gf1 nodad'
    ip -6 route add 2001:db8:77::2/128 via fd77::2
fi
(ip netns exec net python3 "$src/classroom/tests/stage2-net.py" serve 8080 > /dev/null 2>&1 &)
firewall-cmd -q --zone goldfish --change-interface gf0
sleep 1

if [ ! -e /usr/bin/systemctl.real ]; then
    mv /usr/bin/systemctl /usr/bin/systemctl.real
    printf '#!/bin/sh\necho "$*" >> /tmp/goldfish-test-power.log\n' > /usr/bin/systemctl
    chmod 0755 /usr/bin/systemctl
fi

fake_net=/tmp/goldfish-test-sys-net
mkdir -p $fake_net/eth9/device
echo 1 > $fake_net/eth9/type
echo 52:54:00:12:34:56 > $fake_net/eth9/address
export GOLDFISH_CLASSROOM_TEST_SYS_NET=$fake_net

# The sign icons and the shell probe (TEST ONLY) for the pupil's menu.
install -m 0644 "$src"/classroom/icons/signs/*.svg "$src"/classroom/icons/blocks/*.svg /usr/share/icons/hicolor/symbolic/apps/
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor
probe_ext=/usr/share/gnome-shell/extensions/goldfish-test-probe@wi-wissen.github.io
install -d $probe_ext && install -m 0644 "$src"/classroom/tests/shell-probe/* $probe_ext/
