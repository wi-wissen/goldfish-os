#!/usr/bin/env bash
# Signs an image in the registry with the project's key, and checks the result
# the way the devices do. Nothing is rebuilt or downloaded: the signature is a
# small image of its own next to it, named after the digest, so it holds for
# every tag of that digest.
#
#   sign-image.sh --check-key          is the key there, and does it belong to
#                                      config/signing/main.pub?
#   sign-image.sh IMAGE@sha256:DIGEST  sign and check
#   sign-image.sh --verify IMAGE@sha256:DIGEST | IMAGE:TAG
#                                      only check (needs no key)
#
# The key comes from the environment: SIGNING_KEY (the content of
# main.private) and SIGNING_PASSPHRASE. It is only written to a private
# directory in memory while this script runs. The registry login comes from
# the caller. CONFIG_DIR and TLS_VERIFY=false are for the test
# (.github/test-vm/test-signing.sh).
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
config=${CONFIG_DIR:-$root/config}
tls=${TLS_VERIFY:-true}
umask 077
base=${XDG_RUNTIME_DIR:-/dev/shm}
[ -w "$base" ] || base=/dev/shm
work=$(mktemp -d "$base/goldfish-signing.XXXXXX")
trap 'rm -rf "$work"' EXIT

python3 "$root/build/image-signing.py" check "$config" > /dev/null
mkdir "$work/registries.d"
printf 'default-docker:\n  use-sigstore-attachments: true\n' > "$work/registries.d/signing.yaml"

prepare_key() {
    if [ -z "${SIGNING_KEY:-}" ] || [ -z "${SIGNING_PASSPHRASE:-}" ]; then
        echo "::error::The private key of the image signature is missing: set the secrets IMAGE_SIGNING_KEY and IMAGE_SIGNING_PASSPHRASE of the environment \"signing\" (config/signing/README.md)." >&2
        exit 1
    fi
    printf '%s\n' "$SIGNING_KEY" > "$work/key"
    printf '%s\n' "$SIGNING_PASSPHRASE" > "$work/passphrase"
    unset SIGNING_KEY SIGNING_PASSPHRASE
}

# Signs an empty image in a directory and checks it with main.pub.
check_key() {
    prepare_key
    mkdir "$work/empty" "$work/signed"
    printf 'Directory Transport Version: 1.1\n' > "$work/empty/version"
    printf '{"architecture":"amd64","os":"linux","rootfs":{"type":"layers","diff_ids":[]}}' > "$work/config"
    digest=$(sha256sum "$work/config" | cut -d ' ' -f 1)
    printf '{"schemaVersion":2,"mediaType":"application/vnd.oci.image.manifest.v1+json","config":{"mediaType":"application/vnd.oci.image.config.v1+json","digest":"sha256:%s","size":%s},"layers":[]}' \
        "$digest" "$(stat -c %s "$work/config")" > "$work/empty/manifest.json"
    mv "$work/config" "$work/empty/$digest"
    skopeo --insecure-policy copy --quiet --sign-by-sigstore-private-key "$work/key" \
        --sign-passphrase-file "$work/passphrase" --sign-identity localhost/key-check:1 \
        "dir:$work/empty" "dir:$work/signed" || {
        echo "::error::The private key cannot be used: is IMAGE_SIGNING_KEY the whole file main.private, and IMAGE_SIGNING_PASSPHRASE its passphrase?" >&2
        exit 1
    }
    jq -n --arg key "$config/signing/main.pub" '{default: [{type: "sigstoreSigned", keyPath: $key,
        signedIdentity: {type: "exactRepository", dockerRepository: "localhost/key-check"}}]}' > "$work/policy.json"
    skopeo --policy "$work/policy.json" copy --quiet "dir:$work/signed" "dir:$work/checked" || {
        echo "::error::The private key does not belong to config/signing/main.pub: the devices would refuse its signatures." >&2
        exit 1
    }
    echo "The private key belongs to config/signing/main.pub."
}

verify() { # REFERENCE
    local repository=${1%@*} options=()
    [[ "${repository##*/}" != *:* ]] || repository=${repository%:*}
    python3 "$root/build/image-signing.py" policy "$repository" "$config"/signing/*.pub > "$work/policy.json"
    [ "$tls" = true ] || options+=(--no-tls)
    ask() { # POLICY REFERENCE
        python3 "$root/system/usr/libexec/goldfish/goldfish-image-signature" --policy "$1" \
            --registries-d "$work/registries.d" "${options[@]}" "$2"
    }
    # An old skopeo (1.13) opens an image without asking the policy at all, so
    # that everything looks accepted: a policy that refuses all must refuse.
    printf '{"default": [{"type": "reject"}]}\n' > "$work/reject.json"
    local answer=0
    ask "$work/reject.json" "$1" 2> "$work/reject.err" || answer=$?
    if [ "$answer" = 0 ]; then
        echo "::error::$(skopeo --version) does not check signatures here; a newer skopeo is needed." >&2
        exit 1
    elif [ "$answer" != 3 ]; then
        cat "$work/reject.err" >&2
        echo "::error::$1 could not be asked (see above)." >&2
        exit 1
    fi
    ask "$work/policy.json" "$1" || {
        echo "::error::$1: the devices would not accept this image (see above)." >&2
        exit 1
    }
    echo "$1 has a signature the devices accept."
}

case "${1:-}" in
    --check-key) check_key ;;
    --verify) verify "$2" ;;
    *@sha256:*)
        prepare_key
        repository=${1%@*}
        digest=${1##*@}
        skopeo --insecure-policy --registries.d "$work/registries.d" copy --quiet --preserve-digests \
            --src-tls-verify="$tls" --dest-tls-verify="$tls" \
            --sign-by-sigstore-private-key "$work/key" --sign-passphrase-file "$work/passphrase" \
            --sign-identity "$repository:signed" "docker://$1" "docker://$repository@$digest"
        verify "$1"
        ;;
    *) sed -n '2,/^set /s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac
