#!/usr/bin/env bash
# Test of the image signature (build/image-signing.py, .github/sign-image.sh,
# goldfish-image-signature) with throw-away keys and tiny images against a
# local registry without TLS, never the real one:
#
#   test-signing.sh REGISTRY REPOSITORY [CACHE]
#
# CACHE is a pull-through cache of REGISTRY (zot with the settings of
# server/cache/zot.json); with it everything is also asked through the
# cache. Needs skopeo, jq and python3; root only if skopeo needs it.
set -euo pipefail

registry=$1
repository=$1/$2
cache=${3:-}
root=$(cd "$(dirname "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
fail() {
    echo "::error::FAIL: $*" >&2
    exit 1
}
pass() { echo "PASS: $*"; }
export TLS_VERIFY=false

for keys in school other; do python3 "$root/build/image-signing.py" new "$work/$keys" > /dev/null; done
install -d "$work/config/signing"
printf 'IMAGE=%s\n' "$repository" > "$work/config/school.env"
export CONFIG_DIR=$work/config
key() { # DIRECTORY NAME
    SIGNING_KEY=$(cat "$work/$1/$2.private") SIGNING_PASSPHRASE=$(cat "$work/$1/$2.passphrase")
    export SIGNING_KEY SIGNING_PASSPHRASE
}

# --- The build stops without the keys --------------------------------------------
! python3 "$root/build/image-signing.py" install "$work/config" "$work/root" 2> "$work/err" ||
    fail "the build goes on without public keys"
grep -q 'main.pub.*the public keys of the image signature are missing' "$work/err" || fail "no clear message: $(cat "$work/err")"
[ ! -e "$work/root" ] || fail "something was installed without keys"
cp "$work/school/main.pub" "$work/school/spare.pub" "$work/config/signing/"
python3 "$root/build/image-signing.py" install "$work/config" "$work/root"
pass "the build stops with a clear message without the public keys, and installs them otherwise"

# --- The private key ---------------------------------------------------------------
sign() { "$root/.github/sign-image.sh" "$@"; }
key school main
sign --check-key > /dev/null || fail "the right private key is refused"
key other main
! sign --check-key > /dev/null 2>&1 || fail "a private key that does not belong to main.pub is accepted"
key school main
! SIGNING_PASSPHRASE=wrong sign --check-key > /dev/null 2>&1 || fail "a wrong passphrase is accepted"
! SIGNING_KEY='' sign --check-key > /dev/null 2>&1 || fail "a missing private key is accepted"
pass "the private key is checked against main.pub"

# --- A file: SHA256SUMS of a release ------------------------------------------------
echo "0123  goldfish-netinstaller.img.xz" > "$work/SHA256SUMS"
"$root/.github/sign-file.sh" "$work/SHA256SUMS" > /dev/null || fail "SHA256SUMS could not be signed"
verified() { openssl dgst -sha256 -verify "$work/school/main.pub" -signature "$work/SHA256SUMS.sig" "$work/SHA256SUMS" 2>&1 || true; }
[ "$(verified)" = "Verified OK" ] || fail "OpenSSL does not accept the signature: $(verified)"
echo "4567  goldfish-installer.img.xz" >> "$work/SHA256SUMS"
[ "$(verified)" != "Verified OK" ] || fail "a changed SHA256SUMS still counts as signed"
key other main
! "$root/.github/sign-file.sh" "$work/SHA256SUMS" > /dev/null 2>&1 || fail "a key that does not belong to main.pub signs"
[ ! -e "$work/SHA256SUMS.sig" ] || fail "the signature of a wrong key was kept"
key school main
pass "SHA256SUMS signed; OpenSSL checks it with main.pub and refuses a changed file"

# --- A skopeo that opens images without asking the policy, as version 1.13 -------------
install -d "$work/old"
cat > "$work/old/skopeo" <<EOF
#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if "experimental-image-proxy" in args and "--policy" in args:
    args[args.index("--policy") + 1] = "$work/old/policy.json"
os.execv("$(command -v skopeo)", ["skopeo", *args])
EOF
chmod +x "$work/old/skopeo"
echo '{"default": [{"type": "insecureAcceptAnything"}]}' > "$work/old/policy.json"

# --- Images: unsigned, signed, signed with other keys -------------------------------
make_image() { # NAME: a small image of its own in $work/NAME
    install -d "$work/$1"
    printf 'Directory Transport Version: 1.1\n' > "$work/$1/version"
    printf '{"architecture":"amd64","os":"linux","config":{"Labels":{"name":"%s %s"}},"rootfs":{"type":"layers","diff_ids":[]}}' \
        "$1" "$RANDOM" > "$work/blob"
    local digest
    digest=$(sha256sum "$work/blob" | cut -d ' ' -f 1)
    printf '{"schemaVersion":2,"mediaType":"application/vnd.oci.image.manifest.v1+json","config":{"mediaType":"application/vnd.oci.image.config.v1+json","digest":"sha256:%s","size":%s},"layers":[]}' \
        "$digest" "$(stat -c %s "$work/blob")" > "$work/$1/manifest.json"
    mv "$work/blob" "$work/$1/$digest"
    skopeo --insecure-policy copy --quiet --dest-tls-verify=false "dir:$work/$1" "docker://$repository:$1"
}
digest_of() { skopeo inspect --tls-verify=false --format '{{.Digest}}' "docker://$repository:$1"; }
for name in unsigned signed spare wrong foreign; do make_image "$name"; done
sign "$repository@$(digest_of signed)" > /dev/null || fail "signing failed"
sign "$repository@$(digest_of signed)" > /dev/null || fail "signing twice failed"
PATH="$work/old:$PATH" sign --verify "$repository@$(digest_of signed)" > /dev/null 2> "$work/err" &&
    fail "a skopeo that does not check signatures counts as a check"
grep -q "does not check signatures" "$work/err" || fail "no clear message about such a skopeo: $(cat "$work/err")"
pass "a skopeo that does not check signatures is noticed"
# With the other keys the script itself must report that devices refuse it.
key other main
! sign "$repository@$(digest_of wrong)" > /dev/null 2>&1 || fail "sign-image.sh did not notice a signature with a wrong key"
install -d "$work/registries.d"
printf 'default-docker:\n  use-sigstore-attachments: true\n' > "$work/registries.d/signing.yaml"
sign_as() { # NAME KEY-PREFIX IDENTITY
    skopeo --insecure-policy --registries.d "$work/registries.d" copy --quiet --src-tls-verify=false --dest-tls-verify=false \
        --sign-by-sigstore-private-key "$2.private" --sign-passphrase-file "$2.passphrase" --sign-identity "$3" \
        "docker://$repository:$1" "docker://$repository:$1"
}
sign_as spare "$work/school/spare" "$repository:x"
sign_as foreign "$work/school/main" "$registry/another/image:x"
skopeo --insecure-policy copy --quiet --dest-tls-verify=false "dir:$work/unsigned" "docker://$registry/another/image:x"

# --- What a device accepts -----------------------------------------------------------
# With the rules and the settings the image gets, only the paths of the keys
# point to the test's directory.
policy=$work/policy.json
sed "s|/usr/share/goldfish/signing/|$work/root&|" "$work/root/usr/share/containers/policy.json" > "$policy"
jq -e '.default == [{type: "reject"}]' "$policy" > /dev/null || fail "images the rules do not know are not refused"
ask() { # REFERENCE -> the exit status
    local status=0
    CONTAINERS_REGISTRIES_CONF=$work/registries.conf python3 "$root/system/usr/libexec/goldfish/goldfish-image-signature" \
        --no-tls --policy "$policy" --registries-d "$work/root/usr/share/containers/registries.d" "$1" 2> "$work/err" || status=$?
    echo "$status"
}
expect() { # WAY
    local name
    for name in signed spare; do
        [ "$(ask "$repository:$name")" = 0 ] || fail "$1: the image signed with ${name} is refused: $(cat "$work/err")"
    done
    for name in unsigned wrong foreign; do
        [ "$(ask "$repository:$name")" = 3 ] || fail "$1: the image '${name}' is not refused: $(cat "$work/err")"
    done
    [ "$(ask "$registry/another/image:x")" = 3 ] || fail "$1: another repository is not refused: $(cat "$work/err")"
    [ "$(ask "$repository:missing")" = 1 ] || fail "$1: an image that is not there counts as accepted or refused"
    pass "$1: images signed with the key or the spare key are accepted; unsigned, signed with another key or for another image are refused"
}
: > "$work/registries.conf"
expect "directly"
if [ -n "$cache" ]; then
    printf '[[registry]]\nlocation = "%s"\ninsecure = true\n[[registry.mirror]]\nlocation = "%s"\ninsecure = true\n' \
        "$registry" "$cache" > "$work/registries.conf"
    expect "through the cache"
    # The registry itself out of reach: what comes now is the cache's.
    printf '[[registry]]\nprefix = "%s"\nlocation = "127.0.0.1:1"\ninsecure = true\n[[registry.mirror]]\nlocation = "%s"\ninsecure = true\n' \
        "$registry" "$cache" > "$work/registries.conf"
    [ "$(ask "$repository:signed")" = 0 ] || fail "the cache alone does not give image and signature: $(cat "$work/err")"
    pass "the cache alone gives the image and its signature"
fi
