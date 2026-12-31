#!/usr/bin/env python3
"""The signature of the system image: keys and rules.

    image-signing.py check [CONFIG]          are the public keys there and usable?
    image-signing.py install [CONFIG] [ROOT] [--installer]
                                             the keys and the signature settings into
                                             the image (build/90-signing.sh) or into
                                             the installer's live system
    image-signing.py policy REPOSITORY KEY.pub...
                                             print the rules that accept REPOSITORY
                                             only with a signature by one of the keys
    image-signing.py new DIRECTORY           make the two key pairs (needs skopeo)

CONFIG is the repository's config/ (default: next to this script), with the
public keys in signing/ (config/signing/README.md).

The signature is the "sigstore attachment" the containers library reads
(podman, skopeo, bootc): an image named sha256-DIGEST.sig next to the signed
one. .github/sign-image.sh makes it with skopeo. cosign 3 writes another
format by default (the "bundle"), which the devices do not read.
"""

import base64
import binascii
import glob
import json
import os
import re
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REQUIRED = ("main", "spare")
KEYS_DIR = "/usr/share/goldfish/signing"
POLICY = "/usr/share/containers/policy.json"
# default-docker, not only the image's registry: a device may fetch the image
# from a cache in the school (server/), and the library looks the setting up
# under the name of the registry it asks.
REGISTRIES_D = "/usr/share/containers/registries.d/50-goldfish-signing.yaml"
REGISTRIES_D_TEXT = """\
# Written by build/image-signing.py: read the signatures that lie next to an
# image in its registry, also when the image comes from a cache of the school.
default-docker:
  use-sigstore-attachments: true
"""
# SubjectPublicKeyInfo of an ECDSA P-256 key, what skopeo and cosign make.
P256 = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d030107034200") + b"\x04"
LOCAL_TRANSPORTS = ("containers-storage", "dir", "docker-archive", "docker-daemon", "oci", "oci-archive", "tarball")
ANYTHING = [{"type": "insecureAcceptAnything"}]


class Problem(Exception):
    pass


def key_bytes(path):
    """The public key in PATH; raises Problem if it is not one."""
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if "PRIVATE" in text:
        raise Problem(f"{path} is a private key. It must not be in the repository: replace this key pair.")
    match = re.fullmatch(r"\s*-----BEGIN PUBLIC KEY-----\s+([A-Za-z0-9+/=\s]+?)\s+-----END PUBLIC KEY-----\s*", text)
    try:
        data = base64.b64decode("".join(match.group(1).split()), validate=True) if match else b""
    except binascii.Error:
        data = b""
    if len(data) != 91 or not data.startswith(P256):
        raise Problem(f"{path} is not a public key as image-signing.py new makes it (ECDSA P-256, PEM).")
    return data


def public_keys(config):
    """The paths of the public keys in CONFIG/signing, main.pub first."""
    directory = os.path.join(config, "signing")
    missing = [f"{name}.pub" for name in REQUIRED if not os.path.isfile(os.path.join(directory, f"{name}.pub"))]
    if missing:
        raise Problem(
            f"config/signing/ has no {' and no '.join(missing)}: the public keys of the image signature are missing. "
            "Make the key pairs with \"build/image-signing.py new DIRECTORY\" and put the .pub files there "
            "(config/signing/README.md).")
    for path in glob.glob(os.path.join(directory, "*")):
        if not path.endswith((".pub", "README.md")):
            raise Problem(f"{path} does not belong into config/signing/ (only public keys, NAME.pub).")
    paths = [os.path.join(directory, f"{name}.pub") for name in REQUIRED]
    paths += sorted(set(glob.glob(os.path.join(directory, "*.pub"))) - set(paths))
    seen = {}
    for path in paths:
        data = key_bytes(path)
        if data in seen:
            raise Problem(f"{path} is the same key as {seen[data]}; the spare key must be a key of its own.")
        seen[data] = path
    return paths


def image_repository(config):
    with open(os.path.join(config, "school.env"), encoding="utf-8") as f:
        match = re.search(r'^IMAGE="?([^"\s]+)"?\s*$', f.read(), re.MULTILINE)
    if not match:
        raise Problem("IMAGE is not set in config/school.env")
    return match.group(1).lower()


def container_repositories(path):
    """The images of the school server's containers (server/containers.list),
    without their version."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = [line.strip() for line in f]
    except FileNotFoundError:
        return []
    return [line.split("=", 1)[1].rsplit(":", 1)[0]
            for line in lines if line and not line.startswith("#")]


def policy(repository, keys, pinned=()):
    """containers-policy.json: REPOSITORY only with a signature by one of
    KEYS (paths), whatever its tag; the PINNED repositories (fetched by
    digest) and local images as they are; nothing else."""
    docker = {name: ANYTHING for name in pinned}
    docker[repository] = [{"type": "sigstoreSigned", "keyPaths": list(keys),
                           "signedIdentity": {"type": "matchRepository"}}]
    transports = {name: {"": ANYTHING} for name in LOCAL_TRANSPORTS}
    return {"default": [{"type": "reject"}], "transports": {"docker": docker, **transports}}


def write(path, text):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path, 0o644)


def install(config, root, installer=False):
    paths = public_keys(config)
    installed = []
    for path in paths:
        target = f"{KEYS_DIR}/{os.path.basename(path)}"
        with open(path, encoding="utf-8") as f:
            write(root + target, f.read())
        installed.append(target)
    write(root + REGISTRIES_D, REGISTRIES_D_TEXT)
    pinned = [] if installer else container_repositories(os.path.join(config, "../server/containers.list"))
    write(root + POLICY, json.dumps(policy(image_repository(config), installed, pinned), indent=2) + "\n")


def new(directory):
    os.makedirs(directory, mode=0o700, exist_ok=True)
    if subprocess.run(["git", "-C", directory, "rev-parse", "--git-dir"], capture_output=True).returncode == 0:
        raise Problem(f"{directory} is inside a Git repository; choose a directory outside of it.")
    os.umask(0o077)
    for name in REQUIRED:
        prefix = os.path.join(directory, name)
        for suffix in (".private", ".pub", ".passphrase"):
            if os.path.exists(prefix + suffix):
                raise Problem(f"{prefix}{suffix} exists already; nothing was changed.")
    for name in REQUIRED:
        prefix = os.path.join(directory, name)
        with open(prefix + ".passphrase", "w", encoding="utf-8") as f:
            f.write(secrets.token_urlsafe(32) + "\n")
        subprocess.run(["skopeo", "generate-sigstore-key", "--output-prefix", prefix,
                        "--passphrase-file", prefix + ".passphrase"], check=True, stdout=subprocess.DEVNULL)
    print(f"{directory}: main and spare, each with NAME.pub (public, into config/signing/), "
          "NAME.private and NAME.passphrase (secret).")


def main(argv):
    args = [arg for arg in argv if arg != "--installer"]
    command, args = (args[0], args[1:]) if args else ("", [])
    default = os.path.join(HERE, "../config")
    if command == "check" and len(args) <= 1:
        for path in public_keys(args[0] if args else default):
            print(f"{os.path.basename(path)}: ok")
    elif command == "install" and len(args) <= 2:
        install(args[0] if args else default, args[1] if len(args) > 1 else "", "--installer" in argv)
    elif command == "policy" and len(args) >= 2:
        for path in args[1:]:
            key_bytes(path)
        print(json.dumps(policy(args[0], [os.path.abspath(path) for path in args[1:]]), indent=2))
    elif command == "new" and len(args) == 1:
        new(os.path.abspath(args[0]))
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Problem as problem:
        prefix = "::error::" if os.environ.get("GITHUB_ACTIONS") else ""
        print(f"{prefix}{problem}", file=sys.stderr)
        sys.exit(1)
