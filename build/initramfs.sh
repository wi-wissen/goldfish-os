#!/usr/bin/env bash
# Builds the initramfs again, with Goldfish's boot screen watermark (from
# build/80-branding.sh) and this image's keyboard layout (/etc/vconsole.conf
# from build/40-language.sh). Run from the Containerfile in a layer of its
# own, after the numbered build steps and before build/os-release.sh (dracut
# copies os-release into the initramfs, and the version in it changes with
# every build; this step puts only the name there).
#
# The initramfs is about 250 MB and does not change from one build to the
# next as long as the base image, the packages and config/ stay the same
# (dracut --reproducible). In a layer of its own, with fixed file times, the
# layer is byte for byte the same, so devices download it again only when
# its content changes, not with every build. Every file this step writes
# gets the time of the kernel file of the base image.
set -euo pipefail

marker=$(mktemp)
kernel=$(ls /usr/lib/modules)
[ "$(wc -w <<< "$kernel")" -eq 1 ] || {
    echo "Expected exactly one kernel in /usr/lib/modules, found: ${kernel}" >&2
    exit 1
}
modules=/usr/lib/modules/${kernel}

# The boot screen and the messages of the initramfs (systemd's "Welcome to
# ...") use the name from os-release, which dracut copies into the
# initramfs (and writes initrd-release from). Put the system's name
# (OS_NAME from config/school.env) there now, without the version: the
# version changes with every build and would change this layer too. The
# last build step (build/os-release.sh) writes the same name again, with the
# version.
os_name=$(bash /ctx/system/usr/libexec/goldfish/env-value /ctx/config/school.env OS_NAME)
: "${os_name:?OS_NAME is not set in config/school.env}"
os_release=$(readlink -f /usr/lib/os-release)
sed -i -E '/^(NAME|PRETTY_NAME)=/d' "$os_release"
printf 'NAME="%s"\nPRETTY_NAME="%s"\n' "$os_name" "$os_name" >> "$os_release"

# dracut needs the directory that /root points to in the image; it is empty
# and removed again.
roothome_created=false
if [ ! -e /var/roothome ]; then
    mkdir /var/roothome
    roothome_created=true
fi
# Plymouth's dracut module looks up fonts with fontconfig, which would renew
# the system's font caches (their stored directory times never match inside
# a container); those caches would then differ in every build. Fontconfig
# writes to the first writable cache directory, so a temporary one comes
# first here.
fontconfig_dir=$(mktemp -d)
cat > "${fontconfig_dir}/fonts.conf" <<CONF
<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">
<fontconfig>
  <cachedir>${fontconfig_dir}/cache</cachedir>
  <include ignore_missing="no">/etc/fonts/fonts.conf</include>
</fontconfig>
CONF
FONTCONFIG_FILE=${fontconfig_dir}/fonts.conf \
    dracut --no-hostonly --reproducible --force --kver "$kernel" "${modules}/initramfs.img"
rm -rf "$fontconfig_dir"
if $roothome_created; then
    rmdir /var/roothome
fi
chmod 0644 "${modules}/initramfs.img"
# Check that the boot screen in the initramfs got the new picture.
lsinitrd -f usr/share/plymouth/themes/spinner/watermark.png "${modules}/initramfs.img" |
    cmp - /usr/share/plymouth/themes/spinner/watermark.png
# ... and the system's name.
lsinitrd -f usr/lib/initrd-release "${modules}/initramfs.img" | grep -qx "NAME=\"${os_name}\"" || {
    echo "The initramfs does not carry NAME=\"${os_name}\" in initrd-release:" >&2
    lsinitrd -f usr/lib/initrd-release "${modules}/initramfs.img" >&2 || true
    exit 1
}
echo "initramfs of ${kernel} rebuilt with the Goldfish watermark: $(sha256sum < "${modules}/initramfs.img" | cut -d' ' -f1)"

# Fixed file times for everything this step changed, and for all directories
# above it: the layer stores those directories too, with their times from the
# build steps before (2026.12.13.12 and .13 differed only in the times of
# usr/lib and usr/lib/modules).
time=$(stat -c %Y "${modules}/vmlinuz")
find /usr /etc /var -xdev -newer "$marker" -print0 |
    while IFS= read -r -d '' path; do
        while [ "$path" != / ]; do
            printf '%s\0' "$path"
            path=$(dirname "$path")
        done
    done | sort -zu | xargs -0 touch -h -d "@${time}"
rm -f "$marker"
