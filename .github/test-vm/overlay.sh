#!/usr/bin/env bash
# Runs in the derived layer of overlay.Containerfile: installs the branch's
# system/ files (as build/30-system.sh does, without the rest of that step)
# and the optional parts that change in the stages of the school server
# (build/87-server.sh, build/85-netdrives.sh for the sign-in of Meine
# Dateien at the school server), the classroom management
# (build/86-classroom.sh, with the teacher permission and power of stage S5),
# the desktop defaults of config/dconf/ and the apps of config/flatpaks.list
# (as build/50-desktop.sh copies them) and the desktop layouts with their
# packages (build/88-layouts.sh: Dash to Dock, Tiling Assistant and Sushi
# from Fedora's repositories, installed in this layer). Files deleted on the branch stay in
# the image: the full image build is the final proof.
set -euo pipefail
# (and the SSH sockets of systemd off, as there)
mkdir -p /etc/systemd/system-generators
ln -sf /dev/null /etc/systemd/system-generators/systemd-ssh-generator
cd /ctx/system
find . -mindepth 1 -type d | while IFS= read -r path; do
    [ -d "/${path#./}" ] || install -d -m 0755 "/${path#./}"
done
find . -type f | while IFS= read -r path; do
    case "$path" in
        ./usr/bin/* | ./usr/libexec/*) mode=0755 ;;
        *) mode=0644 ;;
    esac
    install -m "$mode" "$path" "/${path#./}"
done
find . -type l -exec cp -P {} /{} \;
# The lists of extensions that the optional parts wrote in the published
# image start from its config/dconf/local.d/; they are written again below
# from the branch's (netdrives/install.sh, classroom/install.sh).
rm -f /etc/dconf/db/local.d/95-goldfish-netdrives /etc/dconf/db/local.d/96-goldfish-classroom
for dir in /ctx/config/dconf/*.d; do
    db=/etc/dconf/db/$(basename "$dir")
    install -d -m 0755 "$db" "$db/locks"
    find "$dir" -maxdepth 1 -type f -exec install -m 0644 -t "$db" {} +
    [ ! -d "$dir/locks" ] || find "$dir/locks" -maxdepth 1 -type f -exec install -m 0644 -t "$db/locks" {} +
done
dconf update
# The app list, its .flatpakref files, overrides and default apps
# (build/70-apps.sh); LibreOffice's profile of older published images goes.
rm -rf /usr/share/goldfish/flatpakrefs /usr/share/goldfish/flatpak-overrides \
    /usr/share/goldfish/home-template/.var/app/org.libreoffice.LibreOffice
bash /ctx/build/70-apps.sh
# The wallpapers of GNOME and Fedora (build/20-remove-packages.sh), which
# Settings must not offer next to "Darstellung".
bash /ctx/build/remove-wallpapers.sh
# The wallpaper selection, in every image (build/50-desktop.sh).
python3 /ctx/build/install-wallpapers.py /ctx/config /usr/share/backgrounds/goldfish
install -m 0644 /ctx/config/WALLPAPER-CREDITS.md /usr/share/backgrounds/goldfish/CREDITS.md
# The keys and rules of the image signature. A checkout without the public
# keys can still be tested; the image build stops without them.
if [ -f /ctx/config/signing/main.pub ]; then
    bash /ctx/build/90-signing.sh
else
    echo "WARNING: config/signing/ has no keys; the overlay keeps the signature settings of the published image" >&2
fi
bash /ctx/build/85-netdrives.sh
bash /ctx/build/86-classroom.sh
bash /ctx/build/87-server.sh
# After the optional parts, which add their extensions to the list.
bash /ctx/build/88-layouts.sh
# A new unit of system/ and the one program of classroom/ that reads the
# school key (the image build enables and installs them in 30-system.sh and
# classroom/install.sh).
bash /ctx/build/login-lock.sh
# What build/30-system.sh sets up besides the files of system/: the note in
# Downloads, the sign-in of guest without a password, and that admin cannot
# change its own password.
rm -rf /usr/share/goldfish/downloads-note
cp -r --no-preserve=all /ctx/config/downloads-note /usr/share/goldfish/downloads-note
sed -i 's/^schule$/guest/' /etc/security/sepermit.conf
grep -q -x guest /etc/security/sepermit.conf || echo guest >> /etc/security/sepermit.conf
# Firefox's profile of a published image from before 2027 names its add-ons
# and language packs below /var/home/schule: without this Firefox is English.
# It writes addonStartup.json.lz4 again from extensions.json.
template=/usr/share/goldfish/home-template
if grep -rq --binary-files=without-match /var/home/schule "$template"; then
    grep -rlZ --binary-files=without-match /var/home/schule "$template" | xargs -0 sed -i 's|/var/home/schule|/var/home/guest|g'
    find "$template" -name addonStartup.json.lz4 -delete
fi
passwd_pam=/etc/pam.d/passwd
[ -e "$passwd_pam" ] || cp /usr/lib/pam.d/passwd "$passwd_pam"
grep -q pam_succeed_if "$passwd_pam" ||
    sed -i '0,/^password/s//password   requisite\tpam_succeed_if.so use_uid user != admin quiet\n&/' "$passwd_pam"
systemctl enable goldfish-rename-account.service goldfish-secrets.service goldfish-account-db.socket goldfish-day.timer goldfish-day-sleep.service goldfish-home-cleanup.timer goldfish-printer-filter.service
install -m 0755 /ctx/classroom/goldfish-classroom-prepare /usr/libexec/goldfish-classroom/goldfish-classroom-prepare
