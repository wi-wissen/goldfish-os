#!/usr/bin/env bash
# Install Goldfish OS's own system parts: the files in system/ (accounts,
# reset at boot, updates, Device Info and the admin tools), the school
# configuration they read, the home template and the logo.
set -euo pipefail

school_env=/ctx/config/school.env

# Copies the directory tree $1 to $2 with fixed modes, independent of the
# modes in the Git checkout and of the umask: directories 0755, files 0644,
# and 0755 for the programs in usr/bin/ and usr/libexec/. Directories that
# exist already (such as /etc) keep their mode.
install_tree() {
    local source=$1 target=$2 path mode
    (cd "$source" && find . -mindepth 1 -type d) | while IFS= read -r path; do
        [ -d "${target}/${path}" ] || install -d -m 0755 "${target}/${path}"
    done
    (cd "$source" && find . -type f) | while IFS= read -r path; do
        case "$path" in
            ./usr/bin/* | ./usr/libexec/*) mode=0755 ;;
            *) mode=0644 ;;
        esac
        install -m "$mode" "${source}/${path}" "${target}/${path}"
    done
    # Symbolic links, if any, are copied as they are.
    (cd "$source" && find . -type l) | while IFS= read -r path; do
        cp -P "${source}/${path}" "${target}/${path}"
    done
}

# system/ mirrors the file system: system/usr/bin/x ends up as /usr/bin/x.
install_tree /ctx/system /

# Configuration and template from config/.
install -d -m 0755 /usr/share/goldfish
install -m 0644 "$school_env" /usr/share/goldfish/school.env
rm -rf /usr/share/goldfish/home-template
install -d -m 0755 /usr/share/goldfish/home-template
install_tree /ctx/config/home-template /usr/share/goldfish/home-template
find /usr/share/goldfish/home-template -name .gitkeep -delete
# The note in Downloads of guest, one directory per language (see
# goldfish-home-folders); every language needs its name, both texts and the
# paragraph for devices that keep files.
rm -rf /usr/share/goldfish/downloads-note
install_tree /ctx/config/downloads-note /usr/share/goldfish/downloads-note
for dir in /usr/share/goldfish/downloads-note/*/; do
    for file in name with-netdrives.txt without-netdrives.txt kept.txt; do
        [ -s "${dir}${file}" ] || { echo "config/downloads-note/$(basename "$dir")/${file} is missing or empty" >&2; exit 1; }
    done
done
# The login keyring of guest (config/home-template/.local/share/keyrings/):
# an empty keyring in the plain format that gnome-keyring writes for an empty
# password. guest logs in without a password, so an encrypted keyring could
# never be unlocked, and apps that store a secret would ask for a keyring
# password. The secret service (oo7-daemon, gnome-keyring) opens a plain
# keyring without asking. What guest stores there is not encrypted, but it
# is private to guest and gone at the next boot, like everything in the home.
if [ -d /usr/share/goldfish/home-template/.local/share/keyrings ]; then
    chmod 0700 /usr/share/goldfish/home-template/.local/share/keyrings
    chmod 0600 /usr/share/goldfish/home-template/.local/share/keyrings/*
fi

# The goldfish mark is the icon of Device Info, the admin tools and the
# update notification.
install -D -m 0644 /ctx/branding/mark.svg /usr/share/icons/hicolor/scalable/apps/goldfish-os.svg
gtk-update-icon-cache --force --quiet /usr/share/icons/hicolor

# How often devices look for a new image, and the random delays that spread
# the downloads of many devices (UPDATE_INTERVAL, UPDATE_RANDOM_DELAY,
# APPS_UPDATE_RANDOM_DELAY in school.env). Fails on a missing or invalid value.
bash /ctx/build/update-timers.sh "$school_env" /

# "Update now" works for the account admin only (polkit, 10-goldfish.rules);
# its menu entry uses TryExec with a link that only admin can reach
# (goldfish-apply-setup --boot), so the shared account does not see it. Device
# setup is in every account's menu: outside the admin account it asks for
# a password before it shows anything.
chmod 0755 /usr/bin/goldfish-update-now /usr/bin/goldfish-device-setup

# The account admin cannot change its own password (Settings and the program
# passwd both use this PAM service): whoever learned it could lock the others
# out. root sets it, in Device setup or in a terminal.
passwd_pam=/etc/pam.d/passwd
[ -e "$passwd_pam" ] || cp /usr/lib/pam.d/passwd "$passwd_pam"
if ! grep -q pam_succeed_if "$passwd_pam"; then
    sed -i '0,/^password/s//password   requisite	pam_succeed_if.so use_uid user != admin quiet\n&/' "$passwd_pam"
fi
grep -A1 'pam_succeed_if.so use_uid user != admin' "$passwd_pam" | grep -q 'system-auth' ||
    { echo "The PAM service passwd does not look as expected: admin could change its own password" >&2; exit 1; }

# Fail early if one of the Python tools has a syntax error, and check that
# the shell and the Python reader of KEY=value files agree.
python3 -c 'import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]' \
    /usr/bin/goldfish-device-info /usr/bin/goldfish-update-now /usr/bin/goldfish-device-setup \
    /usr/libexec/goldfish/goldfish-apply-setup /usr/libexec/goldfish/goldfish-apps \
    /usr/libexec/goldfish/goldfish-home-folders \
    /usr/lib/goldfish/goldfish_common.py /usr/lib/goldfish/goldfish_hosts.py \
    /usr/lib/goldfish/goldfish_config.py /usr/lib/goldfish/goldfish_update.py /usr/lib/goldfish/goldfish_passwords.py \
    /usr/lib/goldfish/goldfish_school_key.py \
    /usr/libexec/goldfish/goldfish-update-channel /usr/libexec/goldfish/goldfish-account-db \
    /usr/lib/goldfish/goldfish_appearance.py /usr/libexec/goldfish/goldfish-day /usr/lib/goldfish/goldfish_day.py
python3 -B /ctx/build/check-env-parsers.py /usr/libexec/goldfish/env-value /usr/lib/goldfish

# goldfish-printer-filter uses it.
rpm --query iptables-nft > /dev/null

systemctl enable \
    goldfish-rename-account.service \
    goldfish-reset-home.service \
    goldfish-firstboot-setup.service \
    goldfish-secrets.service \
    goldfish-device-config.service \
    goldfish-printers.service \
    goldfish-wallpaper.service \
    goldfish-update-check.timer \
    goldfish-update.timer \
    goldfish-day.timer \
    goldfish-home-cleanup.timer \
    goldfish-printer-filter.service \
    goldfish-day-sleep.service \
    goldfish-check-now.socket \
    goldfish-account-db.socket

# No saved radio switches are restored at boot (airplane mode,
# Wi-Fi or Bluetooth switched off by a user): systemd-rfkill would set the
# next user's radios as the last user left them. Without it every radio
# starts switched on, as the kernel brings it up.
systemctl mask systemd-rfkill.service systemd-rfkill.socket

# bootc's own update timer would restart the device after an update, and
# rpm-ostree's automatic updates would compete with goldfish-update. Neither
# may ever run.
systemctl mask bootc-fetch-apply-updates.timer rpm-ostreed-automatic.timer

# The installed system has no fstab and no /boot partition: /boot is the
# directory of the root partition that ostree binds to /boot at boot. Then
# systemd-gpt-auto-generator puts an automount for the EFI system partition
# on /boot, under that bind mount. At the shutdown systemd stops the
# automount, which detaches the bind mount too, before ostree-finalize-staged
# writes the staged update to /boot ("Remounting /boot read-write: Invalid
# argument"), so the update would never be booted. Without the automount the
# EFI system partition stays unmounted; bootupd mounts it when it needs it
# (the VM test runs bootupctl status and update to show this). The same error
# message is reported upstream in https://github.com/bootc-dev/bootc/issues/1673.
# An empty /efi directory is no alternative: systemd-gpt-auto-generator(8)
# mounts the ESP to /efi only when an XBOOTLDR partition uses /boot.
systemctl mask boot.automount

# Lid switch from config/lid-switch.conf (only the lid keys and the values
# listed there, so that a typo fails the build instead of being ignored by
# logind).
python3 - /ctx/config/lid-switch.conf <<'PY'
import re, sys
allowed_keys = {"HandleLidSwitch", "HandleLidSwitchExternalPower", "HandleLidSwitchDocked"}
allowed_values = {"ignore", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate", "poweroff", "lock"}
errors = []
for number, line in enumerate(open(sys.argv[1]), 1):
    line = line.strip()
    if not line or line.startswith("#") or line == "[Login]":
        continue
    match = re.fullmatch(r"([A-Za-z]+)=(\S+)", line)
    if not match or match[1] not in allowed_keys or match[2] not in allowed_values:
        errors.append(f"config/lid-switch.conf line {number}: '{line}' is not one of the allowed lid settings.")
if errors:
    sys.exit("\n".join(errors))
PY
install -D -m 0644 /ctx/config/lid-switch.conf /usr/lib/systemd/logind.conf.d/50-goldfish-lid.conf

# The SSH server is part of the base image but must stay off: Goldfish OS is
# not administered over the network.
if [ "$(systemctl is-enabled sshd.service || true)" != disabled ]; then
    echo "sshd.service is not disabled." >&2
    exit 1
fi
# systemd-ssh-generator would start SSH sockets besides sshd.service at every
# boot (a local one, and one for the host where the device is a virtual
# machine). Nothing here uses them: the classroom management has its own
# socket on port 47100.
mkdir -p /etc/systemd/system-generators
ln -s /dev/null /etc/systemd/system-generators/systemd-ssh-generator
# Firewall: Goldfish's own zone (system/usr/lib/firewalld/zones/goldfish.xml)
# is the default zone of every network connection. It lets in only what the
# image needs (printer discovery, LocalSend, Network Displays). Fedora's
# default zone, FedoraWorkstation, would accept every port above 1024 and SSH.
# /etc/firewalld/firewalld.conf is a link to Fedora's workstation settings;
# it becomes a copy of them with the other default zone.
sed 's/^DefaultZone=.*/DefaultZone=goldfish/' /etc/firewalld/firewalld-workstation.conf > /tmp/firewalld.conf
rm -f /etc/firewalld/firewalld.conf
install -m 0644 /tmp/firewalld.conf /etc/firewalld/firewalld.conf
rm -f /tmp/firewalld.conf
if [ "$(firewall-offline-cmd --get-default-zone)" != goldfish ]; then
    echo "The default firewall zone is not goldfish." >&2
    exit 1
fi
firewall-offline-cmd --check-config
echo "Firewall zone goldfish: $(firewall-offline-cmd --zone=goldfish --list-services) $(firewall-offline-cmd --zone=goldfish --list-ports)"

# The reset of the shared account runs before systemd-logind and the login
# screen requires it. Check that these orderings form no cycle, which systemd
# would break at boot by dropping one of the units.
cycles=$(systemd-analyze verify --man=no graphical.target 2>&1 | grep -i "ordering cycle" || true)
# systemd-analyze leaves a marker in /run, which must be empty in an image.
rm -rf /run/systemd/systemd-units-load
rmdir --ignore-fail-on-non-empty /run/systemd
if [ -n "$cycles" ]; then
    echo "$cycles" >&2
    exit 1
fi
echo "No ordering cycles in graphical.target."

# The root account is locked in the image: its password field in the base image
# is "*" (no password can match). Fail the build if that ever changes. The
# device gets its main password at the installation (goldfish-apply-setup).
root_password=$(awk -F: '$1 == "root" {print $2}' /etc/shadow)
case "$root_password" in
    '!'* | '*'*) echo "root is locked." ;;
    *)
        echo "The root account has a usable password in the base image." >&2
        exit 1
        ;;
esac

# The shared account signs in without a password when it is chosen on the
# login screen (after logging out; at boot GDM's automatic login is used).
# Fedora's GDM PAM stack (/usr/lib/pam.d/gdm-password) starts with
# pam_selinux_permit (pam_sepermit): a user listed in
# /etc/security/sepermit.conf is let in without a password while SELinux is
# enforcing, and refused while it is not. Only gdm-password has it in its
# auth stack: su, sudo, login (text console), polkit and sshd still check
# the password field, which is "*" for guest (no password matches, see
# goldfish-reset-home). sepermit.conf belongs to pam, not to authselect.
grep -q '^auth .*pam_selinux_permit.so' /usr/lib/pam.d/gdm-password ||
    { echo "/usr/lib/pam.d/gdm-password has no pam_selinux_permit: guest could not sign in on the login screen" >&2; exit 1; }
grep -q -x 'guest' /etc/security/sepermit.conf || printf '\n# Goldfish OS: the shared account signs in on the login screen without a password.\nguest\n' >> /etc/security/sepermit.conf
grep -q '^SELINUX=enforcing' /etc/selinux/config ||
    { echo "SELinux is not enforcing: pam_sepermit would refuse guest on the login screen" >&2; exit 1; }

# From its sign-in until its home has been reset after the sign-out, the
# login screen refuses the shared account.
bash /ctx/build/login-lock.sh
