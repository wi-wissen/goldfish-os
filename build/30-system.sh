#!/usr/bin/env bash
# Install Goldfish OS's own system parts: the files in system/ (accounts,
# reset at boot, updates, Device Info and the admin tools), the school
# configuration they read, the home template and the logo.
set -euo pipefail

school_env=/ctx/config/school.env

# Reads KEY from school.env, without running the file as shell code.
school_value() {
    sed -n -E "s/^$1=[\"']?([^\"']*)[\"']?[[:space:]]*\$/\\1/p" "$school_env" | tail -n 1
}

# system/ mirrors the file system: system/usr/bin/x ends up as /usr/bin/x.
cp -r --no-preserve=ownership /ctx/system/. /

# Configuration and template from config/.
install -d -m 0755 /usr/share/goldfish
install -m 0644 "$school_env" /usr/share/goldfish/school.env
rm -rf /usr/share/goldfish/home-template
cp -r --no-preserve=ownership /ctx/config/home-template /usr/share/goldfish/home-template
find /usr/share/goldfish/home-template -name .gitkeep -delete

# The goldfish mark is the icon of Device Info, the admin tools and the
# update notification.
install -D -m 0644 /ctx/branding/mark.svg /usr/share/icons/hicolor/scalable/apps/goldfish-os.svg
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor

# How often devices check for updates, from UPDATE_INTERVAL in school.env.
interval=$(school_value UPDATE_INTERVAL)
if ! systemd-analyze timespan "$interval" > /dev/null; then
    echo "UPDATE_INTERVAL='${interval}' in config/school.env is not a valid time span (example: 3h)." >&2
    exit 1
fi
install -d -m 0755 /usr/lib/systemd/system/goldfish-update.timer.d
cat > /usr/lib/systemd/system/goldfish-update.timer.d/10-interval.conf <<CONF
# Written by build/30-system.sh from UPDATE_INTERVAL in config/school.env.
[Timer]
OnUnitActiveSec=${interval}
CONF

# The admin tools can only be run by members of wheel (the admin account);
# their menu entries use TryExec, so the shared account does not see them.
for tool in goldfish-update-now goldfish-device-setup; do
    chgrp wheel "/usr/bin/${tool}"
    chmod 0750 "/usr/bin/${tool}"
done

# Fail early if one of the Python tools has a syntax error.
python3 -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' \
    /usr/bin/goldfish-device-info /usr/bin/goldfish-update-now /usr/bin/goldfish-device-setup \
    /usr/libexec/goldfish/goldfish-apply-setup /usr/lib/goldfish/goldfish_common.py

systemctl enable \
    goldfish-reset-home.service \
    goldfish-firstboot-setup.service \
    goldfish-firefox-policy.service \
    goldfish-update.timer

# bootc's own update timer would restart the device after an update, and
# rpm-ostree's automatic updates would compete with goldfish-update. Neither
# may ever run.
systemctl mask bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer

# The root account must stay locked: its password field in the base image is
# "*" (no password can match). Fail the build if that ever changes.
root_password=$(awk -F: '$1 == "root" {print $2}' /etc/shadow)
case "$root_password" in
    '!'* | '*'*) echo "root is locked." ;;
    *)
        echo "The root account has a usable password in the base image." >&2
        exit 1
        ;;
esac
