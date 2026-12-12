#!/usr/bin/env bash
# Builds the installer stick image goldfish-installer-<version>.img.
#
#   installer/build-stick.sh IMAGE_REF OUTDIR
#
#   IMAGE_REF  the Goldfish OS image to put on the stick, with its version
#              tag, for example ghcr.io/wi-wissen/goldfish-os:2026.12.12.10
#   OUTDIR     where the .img ends up (and a work directory, OUTDIR/work)
#
# Needs podman, skopeo, mksquashfs (squashfs-tools 4.6 or newer), mkfs.vfat
# and mcopy (dosfstools, mtools), mkfs.ext4 (e2fsprogs) and sfdisk. Runs
# without root: no loop devices, no mounts.
#
# The stick (GPT partition table, x86-64 UEFI):
#
#   1  GOLDFISH      FAT32, "Microsoft basic data", 512 MiB. The drive that
#                    Windows, macOS and Linux show: goldfish.env.example,
#                    goldfish.env, wallpaper.jpg, inventory.csv.
#   2  EFI system    FAT32, boot loader (Fedora's signed shim and GRUB at the
#                    removable-media path EFI/BOOT/BOOTX64.EFI), the boot menu,
#                    kernel and initramfs. Windows gives it no drive letter.
#   3  installer     ext4, "Linux filesystem": the live system
#                    (LiveOS/squashfs.img) and the Goldfish OS image as an OCI
#                    directory (oci/), plus image.env. Windows and macOS ignore
#                    this partition type.
set -euo pipefail

if [ $# -ne 2 ]; then
    echo "usage: $0 IMAGE_REF OUTDIR" >&2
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
log "version ${version}, digest ${digest}"

# --- The live system --------------------------------------------------------

# bootc reads some settings of the image it installs from the system it runs
# on (for example whether the image uses composefs). The live system gets the
# image's copies of these files.
log "settings of the image for bootc install"
mkdir -p "$work/from-image"
podman pull --quiet "$image_ref" > /dev/null
podman run --rm --network none "$image_ref" \
    tar -C / -c usr/lib/ostree/prepare-root.conf usr/lib/bootc/install |
    tar -C "$work/from-image" -x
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
installer_image=localhost/goldfish-installer:build
podman build "${podman_build_opts[@]}" \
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
cat > "$work/payload/image.env" <<EOF
# The Goldfish OS image in oci/ (written by installer/build-stick.sh).
IMAGE=${image_name,,}
VERSION=${version}
DIGEST=${digest}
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
    "$repo/installer/stick/grub.cfg.in" > "$work/esp/EFI/BOOT/grub.cfg"
# GRUB looks for grub.cfg next to itself; Fedora's GRUB also in EFI/fedora.
cp "$work/esp/EFI/BOOT/grub.cfg" "$work/esp/EFI/fedora/grub.cfg"

# --- The GOLDFISH drive -----------------------------------------------------------

# CRLF line ends, so that every Windows editor shows the lines.
sed 's/$/\r/' "$repo/installer/stick/goldfish.env.example" > "$work/goldfish/goldfish.env.example"

# --- Partition images and the stick image ---------------------------------------------

mib() { echo $((($1 + 1048575) / 1048576)); }
goldfish_mib=512
esp_mib=$(($(mib "$(du -sb "$work/esp" | cut -f1)") + 32))
payload_mib=$(($(mib "$(du -sb "$work/payload" | cut -f1)") * 105 / 100 + 64))

log "partitions: GOLDFISH ${goldfish_mib} MiB, EFI ${esp_mib} MiB, installer ${payload_mib} MiB"

truncate -s "${payload_mib}M" "$work/payload.part"
mkfs.ext4 -q -F -L GOLDFISH-SYS -U "$live_uuid" -O ^has_journal -E root_owner=0:0 \
    -d "$work/payload" "$work/payload.part"

# Partition start positions in MiB (aligned to 1 MiB).
p1=1
p2=$((p1 + goldfish_mib))
p3=$((p2 + esp_mib))

# FAT32 with 4 KiB clusters, as Windows formats a drive of this size. The
# "hidden sectors" field holds the partition's start, as Windows writes it.
truncate -s "${goldfish_mib}M" "$work/goldfish.part"
mkfs.vfat -F 32 -s 8 -S 512 -h $((p1 * 2048)) -n GOLDFISH "$work/goldfish.part" > /dev/null
mcopy -i "$work/goldfish.part" "$work/goldfish/goldfish.env.example" ::

truncate -s "${esp_mib}M" "$work/esp.part"
mkfs.vfat -F 32 -S 512 -h $((p2 * 2048)) -n GOLDFISHEFI -i "$esp_id" "$work/esp.part" > /dev/null
mcopy -s -i "$work/esp.part" "$work/esp/EFI" "$work/esp/goldfish" ::

img=$out/goldfish-installer-${version}.img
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
sfdisk --dump "$img"

echo "version=${version}" > "$out/stick.env"
echo "image=${img}" >> "$out/stick.env"
log "done: ${img} ($(du -h --apparent-size "$img" | cut -f1))"
