# shellcheck shell=bash
# The image signature in the VM tests: sourced by the tests whose devices
# update from a local registry (run-test.sh, secrets-test.sh). The project's
# private key is never on a test runner, so the test signs its images with a
# throw-away key, and the device under test gets that key for the test's
# registry next to the rules its image brings.

signing_new_keys() { # WORKDIR
    local root
    root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
    signing_dir=$1/signing
    python3 "$root/build/image-signing.py" new "$signing_dir" > /dev/null
    mkdir -p "$signing_dir/registries.d"
    printf 'default-docker:\n  use-sigstore-attachments: true\n' > "$signing_dir/registries.d/signing.yaml"
}

# Signs HOST_IMAGE:TAG in the registry; DEVICE_IMAGE is the name under which
# the device asks for it. KEY: "main" (the device knows it) or "spare" (it
# does not, see signing_policy).
signing_sign() { # HOST_IMAGE:TAG DEVICE_IMAGE [KEY]
    local key=$signing_dir/${3:-main} digest
    digest=$(skopeo inspect --tls-verify=false --format '{{.Digest}}' "docker://$1")
    skopeo --insecure-policy --registries.d "$signing_dir/registries.d" copy --quiet --preserve-digests \
        --src-tls-verify=false --dest-tls-verify=false \
        --sign-by-sigstore-private-key "$key.private" --sign-passphrase-file "$key.passphrase" \
        --sign-identity "$2:test" "docker://${1%:*}@${digest}" "docker://${1%:*}@${digest}"
}

# The rules of the installed system (its containers-policy.json) with one
# more entry: DEVICE_IMAGE needs a signature by main.
signing_policy() { # POLICY_FILE_OF_THE_IMAGE DEVICE_IMAGE
    sudo jq --arg image "$2" '.transports.docker[$image] = [{type: "sigstoreSigned",
        keyPath: "/etc/goldfish/test-signing.pub", signedIdentity: {type: "matchRepository"}}]' "$1"
}

# Puts key, rules and the setting to read signatures (which images from
# before the signature lack) into a disk; needs the test's put_file.
signing_prepare_disk() { # DEPLOYMENT DEVICE_IMAGE
    put_file "$1/etc/goldfish/test-signing.pub" 0644 etc_t "$(cat "$signing_dir/main.pub")
"
    put_file "$1/etc/containers/policy.json" 0644 etc_t "$(signing_policy "$1/usr/share/containers/policy.json" "$2")
"
    put_file "$1/etc/containers/registries.d/90-goldfish-test.yaml" 0644 etc_t "docker:
  ${2%%/*}:
    use-sigstore-attachments: true
"
}
