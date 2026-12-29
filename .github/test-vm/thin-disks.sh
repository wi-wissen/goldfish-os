# shellcheck shell=bash
# The disks of the VMs, sourced by the tests with several VMs of one image.
#
#   thin_disks FOLDER       makes FOLDER a file system that can share blocks between files
#   copy_disk FROM TO       copies a disk; there it takes no time, and room only for what a VM changes
#
# The disks stay raw files, as before: losetup, mount and grep on them work
# unchanged. The runner's own file system (ext4) cannot share blocks. Without
# mkfs.xfs, or if the mount fails, FOLDER is an ordinary one and copies are full.
thin_disks() {
    local file=$1.xfs loop
    mkdir -p "$1"
    if command -v mkfs.xfs > /dev/null; then
        # Sparse: it takes from the runner's disk only what is written.
        truncate -s 200G "$file"
        # Direct: otherwise every block is twice in the memory the VMs need.
        if mkfs.xfs -q -m reflink=1 "$file" && loop=$(sudo losetup --find --show --direct-io=on "$file") && sudo mount "$loop" "$1"; then
            sudo chown "$(id -u):$(id -g)" "$1"
            log "the disks share their blocks (${1})"
            return 0
        fi
    fi
    echo "::warning::the VMs' disks are full copies: no file system that shares blocks"
}
copy_disk() { cp --reflink=auto --sparse=always "$1" "$2"; }
