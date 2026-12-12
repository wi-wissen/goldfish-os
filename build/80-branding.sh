#!/usr/bin/env bash
# Goldfish OS's logo instead of Fedora's, where the system shows a logo of
# its own: Settings -> About and the boot screen (Plymouth).
#
# Fedora's trademark guidelines ask remixes to replace the Fedora logos.
# Fedora provides the package generic-logos for that: it stands in for
# fedora-logos (both provide "system-logos", which GDM and Plymouth need)
# and contains no Fedora logos. Goldfish's own pictures are then put where
# fedora-logos had its files, so no file of a package is overwritten.
#
# The boot screen is drawn before the root file system is mounted, from the
# initramfs, so the initramfs is built again with the new picture. Fedora's
# dracut configuration for bootc images (20-atomic-bootc-ostree.conf) is made
# for exactly this ("derived container builds regenerate the initramfs").
set -euo pipefail

dnf5 swap -y fedora-logos generic-logos

# Renders an SVG from branding/ to a PNG of the given height.
render_png() { # svg height png
    python3 - "$@" <<'PY'
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
svg, height, png = sys.argv[1], int(sys.argv[2]), sys.argv[3]
GdkPixbuf.Pixbuf.new_from_file_at_scale(svg, -1, height, True).savev(png, "png", [], [])
PY
    chmod 0644 "$3"
}

# Settings -> About: Fedora builds GNOME Settings with fixed logo files
# (meson options distributor_logo and dark_mode_distributor_logo), so the
# LOGO field of os-release is not used there. Put the horizontal lockup,
# light and dark, at those paths, at the size of Fedora's (height 80 pixels).
render_png /ctx/branding/logo-horizontal.svg 80 /usr/share/pixmaps/fedora_logo_med.png
render_png /ctx/branding/logo-horizontal-dark.svg 80 /usr/share/pixmaps/fedora_whitelogo_med.png

# Boot screen: Fedora's theme "bgrt" shows the computer maker's logo and,
# at the bottom, the watermark of the theme "spinner" (light lockup on black,
# at the height of Fedora's watermark).
render_png /ctx/branding/logo-horizontal-dark.svg 43 /usr/share/plymouth/themes/spinner/watermark.png

# Nothing of fedora-logos may be left over.
if rpm -q fedora-logos > /dev/null; then
    echo "fedora-logos is still installed." >&2
    exit 1
fi

# The initramfs, with the new watermark (and this image's keyboard layout,
# /etc/vconsole.conf from build/40-language.sh). dracut needs the directory
# that /root points to in the image; it is empty and removed again.
kernel=$(ls /usr/lib/modules)
[ "$(wc -w <<< "$kernel")" -eq 1 ] || {
    echo "Expected exactly one kernel in /usr/lib/modules, found: ${kernel}" >&2
    exit 1
}
roothome_created=false
if [ ! -e /var/roothome ]; then
    mkdir /var/roothome
    roothome_created=true
fi
dracut --no-hostonly --reproducible --force --kver "$kernel" "/usr/lib/modules/${kernel}/initramfs.img"
if $roothome_created; then
    rmdir /var/roothome
fi
chmod 0644 "/usr/lib/modules/${kernel}/initramfs.img"
# Check that the boot screen in the initramfs got the new picture.
lsinitrd -f usr/share/plymouth/themes/spinner/watermark.png "/usr/lib/modules/${kernel}/initramfs.img" |
    cmp - /usr/share/plymouth/themes/spinner/watermark.png
echo "initramfs of ${kernel} rebuilt with the Goldfish watermark."

# dnf and dracut leave runtime state behind that does not belong in an image;
# bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos /var/tmp/dracut.*
