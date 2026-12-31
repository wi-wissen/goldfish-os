#!/usr/bin/env bash
# Tests the services that other devices reach (school server, Samba, the
# caches, classroom management) with the restrictions of their units, without a
# VM: a published image with the branch laid over it, started with systemd in a
# privileged container; Samba, zot and nginx run in it with Podman.
#
#   container-test.sh [IMAGE]      as root, with Docker, skopeo and python3
#
# Takes about four minutes. CA_BUNDLE=FILE: the certificates to use behind a
# proxy (HTTPS_PROXY). What it cannot show: SELinux (a container has no policy
# of its own), a TPM, pictures of a session. For these there are the VM tests
# server-accounts-only.sh, server-cache-test.sh, server-s5-only.sh,
# secrets-test.sh and classroom-test.sh.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../.." && pwd)
base=${1:-ghcr.io/wi-wissen/goldfish-os:testing}
image=goldfish-services-test
name=goldfish-services-test-$$
work=$(mktemp -d)

finish() {
    result=$?
    docker rm --force "$name" > /dev/null 2>&1 || true
    for _ in $(seq 20); do
        mountpoint --quiet "$work/var" || break
        umount "$work/var" 2> /dev/null || sleep 0.5
    done
    rm -rf "$work"
    exit "$result"
}
trap finish EXIT

# The branch, with the containers an image build would take today.
mkdir "$work/context" "$work/var"
cp -a "$repo/." "$work/context"
rm -rf "$work/context/.git"
python3 "$repo/server/newest-containers.py" > "$work/context/.test-services-lock"
docker build --quiet --build-arg "BASE=$base" --tag "$image" --file "$here/Containerfile" "$work/context" > /dev/null
images=$(sed -n 's/^[a-z]*=//p' "$work/context/.test-services-lock")
rm -rf "$work/context"

truncate --size 9G "$work/var.img"
docker run --rm --volume "$work:/work" "$image" mkfs.xfs -q /work/var.img
mount -o loop "$work/var.img" "$work/var"
docker run --rm --volume "$work/var:/new" "$image" cp -a /var/. /new/
network=(--network host --env HTTPS_PROXY)
if [ -n "${CA_BUNDLE:-}" ]; then
    network+=(--volume "$CA_BUNDLE:/etc/pki/tls/certs/ca-bundle.crt:ro" --volume "$CA_BUNDLE:/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem:ro")
fi
for reference in $images; do
    plain=${reference%@*}
    plain=${plain%:*}@${reference#*@}
    # shellcheck disable=SC2016 # $1 is the inner shell's
    docker run --rm --privileged "${network[@]}" --volume "$work/var:/var" "$image" \
        bash -c 'skopeo --insecure-policy copy --quiet "docker://$1" "containers-storage:$1"' - "$plain" 2>&1 | grep -v 'native diff' || true
done

# Ports below 1024 need the capability here too, as on a device (Docker frees them).
docker run --detach --name "$name" --privileged --sysctl net.ipv4.ip_unprivileged_port_start=1024 --hostname r12-01 --tmpfs /run:exec --tmpfs /tmp \
    --volume "$work/var:/var" --volume "$repo:/repo:ro" "$image" bash /repo/.github/test-services/start.sh > /dev/null
for _ in $(seq 60); do
    case "$(docker exec "$name" systemctl is-system-running 2> /dev/null || true)" in running | degraded) break ;; esac
    sleep 1
done
docker exec "$name" python3 /repo/.github/test-services/checks.py
