#!/usr/bin/bash
# Classroom spike: what a root service at boot would do to announce the
# device in the school network with DNS-SD (Avahi): room and seat number from
# /etc/goldfish/device.env (written by the installer) into TXT records.
# Avahi picks up files in /etc/avahi/services/ by itself.
set -euo pipefail
# shellcheck disable=SC1091
. /etc/goldfish/device.env
version=$(. /usr/lib/os-release && echo "${GOLDFISH_VERSION:-${VERSION_ID:-}}")
cat > /etc/avahi/services/goldfish-classroom.service <<EOF
<?xml version="1.0" standalone='no'?>
<!DOCTYPE service-group SYSTEM "avahi-service.dtd">
<service-group>
  <name replace-wildcards="yes">Goldfish %h</name>
  <service>
    <type>_goldfish-classroom._tcp</type>
    <port>47100</port>
    <txt-record>room=${ROOM}</txt-record>
    <txt-record>seat=${NUMBER}</txt-record>
    <txt-record>version=${version}</txt-record>
  </service>
</service-group>
EOF
restorecon /etc/avahi/services/goldfish-classroom.service 2> /dev/null || true
cat /etc/avahi/services/goldfish-classroom.service
