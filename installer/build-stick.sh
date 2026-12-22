#!/usr/bin/env bash
# Builds the two installer stick images:
#
#   goldfish-installer-<version>.img     the full stick: the live system and
#                                        the Goldfish OS image; boot menu
#                                        "Install from this stick" and
#                                        "Install over the network"
#   goldfish-netinstaller-<version>.img  the network stick: the same live
#                                        system without the image; boot menu
#                                        "Install over the network" only
#
#   installer/build-stick.sh IMAGE_REF OUTDIR [CHANNEL]
#
#   IMAGE_REF  the Goldfish OS image to put on the stick, with its version
#              tag or digest, for example ghcr.io/wi-wissen/goldfish-os:2026.12.12.10
#              or ghcr.io/wi-wissen/goldfish-os@sha256:...
#   OUTDIR     where the .img files end up (and a work directory, OUTDIR/work)
#   CHANNEL    the update channel of the devices installed from the sticks:
#              stable (default) or testing (the sticks of a pre-release). An
#              "updates" in device.json on the stick wins.
#
# Needs podman, skopeo, mksquashfs (squashfs-tools 4.6 or newer), mkfs.vfat
# and mcopy (dosfstools, mtools), mkfs.ext4 (e2fsprogs) and sfdisk. Runs
# without root: no loop devices, no mounts.
#
# Both sticks (GPT partition table, x86-64 UEFI); only partition 3 and the
# boot menu differ:
#
#   1  GOLDFISH      FAT32, "Microsoft basic data", 512 MiB. The drive that
#                    Windows, macOS and Linux show: the folder examples
#                    (example files of the configuration package), the
#                    school's JSON files, a wallpaper, inventory.csv.
#   2  EFI system    FAT32, boot loader (Fedora's signed shim and GRUB at the
#                    removable-media path EFI/BOOT/BOOTX64.EFI), the boot menu,
#                    kernel and initramfs. Windows gives it no drive letter.
#   3  installer     ext4, "Linux filesystem": the live system
#                    (LiveOS/squashfs.img) and image.env; on the full stick
#                    also the Goldfish OS image as an OCI directory (oci/).
#                    Sized to what it holds. Windows and macOS ignore this
#                    partition type.
set -euo pipefail

channel=${3:-stable}
if [ $# -lt 2 ] || [ $# -gt 3 ] || { [ "$channel" != stable ] && [ "$channel" != testing ]; }; then
    echo "usage: $0 IMAGE_REF OUTDIR [stable|testing]" >&2
    exit 2
fi
image_ref=$1
out=$(mkdir -p "$2" && cd "$2" && pwd)
repo=$(cd "$(dirname "$0")/.." && pwd)
work=$out/work
rm -rf "$work"
mkdir -p "$work"/{esp/EFI/BOOT,esp/EFI/fedora,esp/goldfish,payload/LiveOS,goldfish}

log() { echo "==> $*"; }
school_value() { bash "$repo/system/usr/libexec/goldfish/env-value" "$repo/config/school.env" "$1"; }

# Options for "podman build"; a local build behind a proxy may need others.
read -r -a podman_build_opts <<< "${PODMAN_BUILD_OPTS:---pull=newer}"

# --- The image and its version -------------------------------------------

log "image ${image_ref}"
inspect=$(skopeo inspect "docker://${image_ref}")
version=$(jq -r '.Labels["org.opencontainers.image.version"] // empty' <<< "$inspect")
digest=$(jq -r '.Digest' <<< "$inspect")
[ -n "$version" ] || { echo "${image_ref} has no version label" >&2; exit 1; }
log "version ${version}, digest ${digest}, channel ${channel}"

# --- The live system --------------------------------------------------------

# bootc reads some settings of the image it installs from the system it runs
# on (for example whether the image uses composefs). The live system gets the
# image's copies of these files, and the list of the sources a device needs
# on the internet with the apps' names, which the installer checks before it
# erases the disk (missing in images built before the list existed: then
# the installer skips the check).
log "settings of the image for bootc install"
mkdir -p "$work/from-image"
podman pull --quiet "$image_ref" > /dev/null
podman run --rm --network none "$image_ref" \
    sh -c 'cd / && tar -c usr/lib/ostree/prepare-root.conf usr/lib/bootc/install \
        $(ls usr/share/goldfish/required-hosts.json usr/share/goldfish/app-titles.json \
            usr/share/goldfish/flatpaks.list 2> /dev/null)' |
    tar -C "$work/from-image" -x
if [ -f "$work/from-image/usr/share/goldfish/required-hosts.json" ]; then
    log "sources to check: $(jq -r '[.sources[].hosts[].host] | join(" ")' "$work/from-image/usr/share/goldfish/required-hosts.json")"
else
    log "the image has no required-hosts.json; the installer will not check the hosts"
fi
podman rmi "$image_ref" > /dev/null || true

fedora_release=$(sed -n 's|^FROM quay.io/fedora/fedora-silverblue:\([0-9]*\).*|\1|p' "$repo/Containerfile" | head -n 1)
[ -n "$fedora_release" ] || { echo "No Fedora release found in Containerfile" >&2; exit 1; }
live_release=$(sed -n 's|^FROM quay.io/fedora/fedora:\([0-9]*\)@.*|\1|p' "$repo/installer/Containerfile" | head -n 1)
if [ "$live_release" != "$fedora_release" ]; then
    echo "installer/Containerfile uses Fedora ${live_release:-?}, the image Fedora ${fedora_release}." >&2
    echo "Change the FROM line of installer/Containerfile (tag and digest) to Fedora ${fedora_release}." >&2
    exit 1
fi
log "building the live system (Fedora ${fedora_release})"
# The base image is pinned by digest in installer/Containerfile. Fedora
# removes old builds from quay.io after a short time; then the build starts
# from the tag as it is today (podman build --from replaces the first FROM).
from_opts=()
pinned=$(sed -n 's|^FROM \(quay\.io/fedora/fedora:[0-9]*@sha256:[0-9a-f]*\)$|\1|p' "$repo/installer/Containerfile" | head -n 1)
if [ -n "$pinned" ] && ! skopeo inspect --raw "docker://${pinned}" > /dev/null 2>&1; then
    warning="The pinned base image ${pinned} is no longer in the registry; building from ${pinned%@*} as it is today. Update the digest in installer/Containerfile."
    if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::warning::${warning}"; else echo "WARNING: ${warning}" >&2; fi
    from_opts=(--from "${pinned%@*}")
fi
installer_image=localhost/goldfish-installer:build
podman build "${podman_build_opts[@]}" "${from_opts[@]}" \
    --build-context goldfish-image="$work/from-image" \
    --file "$repo/installer/Containerfile" --tag "$installer_image" "$repo"

log "kernel, initramfs and boot loader"
# The initramfs finds the live system on the stick (dmsquash-live) and copies
# it into memory. It is built for any hardware (no-hostonly).
podman run --rm --network none -v "$work/esp:/esp:z" "$installer_image" bash -euo pipefail -c '
    kver=$(ls /usr/lib/modules | head -n 1)
    cp "/usr/lib/modules/${kver}/vmlinuz" /esp/goldfish/vmlinuz
    dracut --quiet --force --no-hostonly --no-hostonly-cmdline \
        --add "dmsquash-live" --omit "plymouth" --kver "$kver" /esp/goldfish/initrd.img
    chmod 0644 /esp/goldfish/initrd.img
    cp /usr/lib/efi/shim/*/EFI/BOOT/BOOTX64.EFI /esp/EFI/BOOT/BOOTX64.EFI
    cp /usr/lib/efi/shim/*/EFI/fedora/mmx64.efi /esp/EFI/BOOT/mmx64.efi
    cp /usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi /esp/EFI/BOOT/grubx64.efi
'

log "live file system (squashfs)"
container=$(podman create "$installer_image")
podman export "$container" |
    mksquashfs - "$work/payload/LiveOS/squashfs.img" -tar -noappend -quiet -comp zstd -Xcompression-level 15
podman rm "$container" > /dev/null

# --- The Goldfish OS image ----------------------------------------------------

log "copying the image into the stick's OCI directory (digests unchanged)"
skopeo copy --preserve-digests "docker://${image_ref}" "oci:${work}/payload/oci:goldfish"
# The copy must be the image whose digest image.env records.
oci_digest=$(skopeo inspect --format '{{.Digest}}' "oci:${work}/payload/oci:goldfish")
if [ "$oci_digest" != "$digest" ]; then
    echo "The OCI copy has the digest ${oci_digest}, the registry ${digest}." >&2
    exit 1
fi
log "OCI copy: ${oci_digest}"
image_name=$(school_value IMAGE)

# The installer partition of the network stick: the same live system (a hard
# link, no copy), no image.
mkdir -p "$work/payload-network/LiveOS"
ln "$work/payload/LiveOS/squashfs.img" "$work/payload-network/LiveOS/squashfs.img"

# image.env on each stick. The installer reads VARIANT: only the full stick
# holds the image (oci/), whose digest DIGEST records. CHANNEL is the update
# channel its devices follow (see goldfish-installer).
cat > "$work/payload/image.env" <<EOF
# The installer stick (written by installer/build-stick.sh): full, with the
# Goldfish OS image in oci/.
VARIANT=full
IMAGE=${image_name,,}
VERSION=${version}
DIGEST=${digest}
CHANNEL=${channel}
EOF
cat > "$work/payload-network/image.env" <<EOF
# The installer stick (written by installer/build-stick.sh): network only,
# without the image; VERSION is the image the stick was built with.
VARIANT=network
IMAGE=${image_name,,}
VERSION=${version}
CHANNEL=${channel}
EOF

# --- Boot menu ------------------------------------------------------------------

esp_id=$(od -An -tx1 -N4 /dev/urandom | tr -d ' \n' | tr a-f A-F)
esp_uuid="${esp_id:0:4}-${esp_id:4:4}"
live_uuid=$(cat /proc/sys/kernel/random/uuid)

# The installer has no system language yet: the menu follows the first entry
# of LANGUAGES. German texts without umlauts, which GRUB's text screen may not show.
case "$(school_value LANGUAGES)" in
    de*) entry_stick="Von diesem Stick installieren" entry_network="Aus dem Netzwerk installieren" ;;
    *) entry_stick="Install from this stick" entry_network="Install over the network" ;;
esac
sed -e "s|@TIMEOUT@|${GRUB_TIMEOUT:-10}|" -e "s|@ESP_UUID@|${esp_uuid}|" -e "s|@LIVE_UUID@|${live_uuid}|g" \
    -e "s|@ENTRY_STICK@|${entry_stick}|" -e "s|@ENTRY_NETWORK@|${entry_network}|" \
    "$repo/installer/stick/grub.cfg.in" > "$work/grub-full.cfg"
# The network stick has no image: its menu has only the network entry.
sed '/^menuentry .* --id stick {$/,/^}$/d' "$work/grub-full.cfg" > "$work/grub-network.cfg"
if grep -q 'goldfish\.source=stick' "$work/grub-network.cfg" ||
    ! grep -q 'goldfish\.source=network' "$work/grub-network.cfg"; then
    echo "The boot menu of the network stick is wrong:" >&2
    cat "$work/grub-network.cfg" >&2
    exit 1
fi

# --- The GOLDFISH drive -----------------------------------------------------------

# The example files of the configuration package, in the folder examples
# (the installer reads only the top level), with CRLF line ends so that
# every Windows editor shows the lines. Each must pass the installer's own
# checks (admin.json, classroom.json and server.json only with their placeholders
# replaced, and desktop.json with a picture next to it).
mkdir -p "$work/goldfish/examples"
for file in "$repo"/installer/stick/examples/*; do
    sed 's/$/\r/' "$file" > "$work/goldfish/examples/${file##*/}"
done
# The configuration editor with all files (built by build/site-docs.py): one page that works offline.
cp "$repo/installer/stick/config-editor.html" "$work/goldfish/examples/config-editor.html"
mkdir -p "$work/example-check"
cp "$work/goldfish/examples/"*.json "$work/example-check/"
sed -i 's/"change-me"/"example-password"/' "$work/example-check/admin.json"
# classroom.json: a throwaway key in place of its placeholder "generate-me".
ssh-keygen -q -t ed25519 -N "" -C example -f "$work/example-key"
python3 -I -c 'import json, sys; json.dump({"version": 1, "private_key": open(sys.argv[1]).read()}, open(sys.argv[2], "w"))' \
    "$work/example-key" "$work/example-check/classroom.json"
rm "$work/example-key" "$work/example-key.pub"
# server.json: a throwaway pairing key in place of its placeholder.
sed -i 's|"generate-me"|"'"$(openssl rand -base64 32)"'"|' "$work/example-check/server.json"
cp "$repo/config/wallpaper.jpg" "$work/example-check/wallpaper.jpg"
GOLDFISH_INSTALLER_LIB="$repo/system/usr/lib/goldfish" python3 -I \
    "$repo/installer/rootfs/usr/libexec/goldfish-installer/goldfish-config" check "$work/example-check" ||
    { echo "The example files in installer/stick/examples/ do not pass the checks." >&2; exit 1; }

# --- Partition images and the stick images ---------------------------------------------

mib() { echo $((($1 + 1048575) / 1048576)); }
goldfish_mib=512
esp_mib=$(($(mib "$(du -sb "$work/esp" | cut -f1)") + 32))

# Partition start positions in MiB (aligned to 1 MiB).
p1=1
p2=$((p1 + goldfish_mib))
p3=$((p2 + esp_mib))

# The GOLDFISH partition, the same on both sticks. FAT32 with 4 KiB clusters,
# as Windows formats a drive of this size. The "hidden sectors" field holds
# the partition's start, as Windows writes it.
truncate -s "${goldfish_mib}M" "$work/goldfish.part"
mkfs.vfat -F 32 -s 8 -S 512 -h $((p1 * 2048)) -n GOLDFISH "$work/goldfish.part" > /dev/null
mcopy -s -i "$work/goldfish.part" "$work/goldfish/examples" ::

# assemble VARIANT PAYLOAD_DIR IMG: one stick image. Only the boot menu and
# the installer partition differ between the variants.
assemble() {
    local variant=$1 payload=$2 img=$3 payload_mib total_mib
    payload_mib=$(($(mib "$(du -sb "$payload" | cut -f1)") * 105 / 100 + 64))
    log "${img##*/}: GOLDFISH ${goldfish_mib} MiB, EFI ${esp_mib} MiB, installer ${payload_mib} MiB"

    rm -f "$work/payload.part" "$work/esp.part"
    truncate -s "${payload_mib}M" "$work/payload.part"
    mkfs.ext4 -q -F -L GOLDFISH-SYS -U "$live_uuid" -O ^has_journal -E root_owner=0:0 \
        -d "$payload" "$work/payload.part"

    # GRUB looks for grub.cfg next to itself; Fedora's GRUB also in EFI/fedora.
    cp "$work/grub-${variant}.cfg" "$work/esp/EFI/BOOT/grub.cfg"
    cp "$work/grub-${variant}.cfg" "$work/esp/EFI/fedora/grub.cfg"
    truncate -s "${esp_mib}M" "$work/esp.part"
    mkfs.vfat -F 32 -S 512 -h $((p2 * 2048)) -n GOLDFISHEFI -i "$esp_id" "$work/esp.part" > /dev/null
    mcopy -s -i "$work/esp.part" "$work/esp/EFI" "$work/esp/goldfish" ::

    rm -f "$img"
    total_mib=$((1 + goldfish_mib + esp_mib + payload_mib + 1))
    truncate -s "${total_mib}M" "$img"
    sfdisk --quiet "$img" <<EOF
label: gpt
unit: sectors
start=$((p1 * 2048)), size=$((goldfish_mib * 2048)), type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="GOLDFISH"
start=$((p2 * 2048)), size=$((esp_mib * 2048)), type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="EFI system partition"
start=$((p3 * 2048)), size=$((payload_mib * 2048)), type=0FC63DAF-8483-4772-8E79-3D69D8477DE4, name="Goldfish installer"
EOF
    dd if="$work/goldfish.part" of="$img" bs=1M seek="$p1" conv=notrunc,sparse status=none
    dd if="$work/esp.part" of="$img" bs=1M seek="$p2" conv=notrunc,sparse status=none
    dd if="$work/payload.part" of="$img" bs=1M seek="$p3" conv=notrunc,sparse status=none
    rm -f "$work/payload.part" "$work/esp.part"
    sfdisk --dump "$img"
    log "done: ${img} ($(du -h --apparent-size "$img" | cut -f1))"
}

img=$out/goldfish-installer-${version}.img
netimg=$out/goldfish-netinstaller-${version}.img
assemble full "$work/payload" "$img"
assemble network "$work/payload-network" "$netimg"

{
    echo "version=${version}"
    echo "digest=${digest}"
    echo "channel=${channel}"
    echo "image=${img}"
    echo "netimage=${netimg}"
} > "$out/stick.env"
