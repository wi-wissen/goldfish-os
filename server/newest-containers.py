#!/usr/bin/env python3
"""The newest version of each container series in containers.list.

    newest-containers.py            prints NAME=IMAGE:TAG@sha256:DIGEST for all,
                                    the content of containers.lock
    newest-containers.py NAME       only the image of NAME

Called by server/install.sh in the image build. Needs skopeo and the
registries; stops with an error if a series has no version or a registry
does not answer, rather than keep an old version silently.
"""

import json
import os
import re
import subprocess
import sys
import time

LIST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "containers.list")
ENTRY = re.compile(r"([a-z]+)=([a-z0-9./-]+):([A-Za-z0-9._*-]*\*[A-Za-z0-9._*-]*)")


def series(path=LIST):
    """{name: (image, series)} of containers.list."""
    found = {}
    with open(path, encoding="utf-8") as f:
        for line in (line.strip() for line in f):
            if line and not line.startswith("#"):
                match = ENTRY.fullmatch(line)
                if not match:
                    raise SystemExit(f"containers.list: not NAME=IMAGE:SERIES with a *: {line}")
                found[match.group(1)] = match.group(2, 3)
    return found


def newest(tags, wanted):
    """The newest of TAGS in the series WANTED; None if there is none."""
    pattern = re.compile("([0-9]+)".join(re.escape(part) for part in wanted.split("*")))
    matches = [(tuple(map(int, match.groups())), match.string) for match in map(pattern.fullmatch, tags) if match]
    return max(matches)[1] if matches else None


def skopeo(*args):
    """The output of skopeo; tried again, as one answer missing from a
    registry should not stop a build."""
    for pause in (5, 20, 0):
        process = subprocess.run(["skopeo", *args], capture_output=True, text=True)
        if process.returncode == 0:
            return process.stdout
        if pause:
            time.sleep(pause)
    raise SystemExit(f"skopeo {' '.join(args)}: {process.stderr.strip()}")


def resolve(image, wanted):
    tag = newest(json.loads(skopeo("list-tags", f"docker://{image}"))["Tags"], wanted)
    if tag is None:
        raise SystemExit(f"{image} has no version of the series {wanted}")
    # The digest of the index of all architectures, as podman pulls it.
    digest = skopeo("inspect", "--no-tags", "--format", "{{.Digest}}", f"docker://{image}:{tag}").strip()
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise SystemExit(f"{image}:{tag} has no digest: {digest}")
    return f"{image}:{tag}@{digest}"


def main(argv):
    entries = series()
    if argv:
        print(resolve(*entries[argv[0]]))
        return
    print("# Written by the image build from server/containers.list: what this image runs.")
    for name, entry in entries.items():
        print(f"{name}={resolve(*entry)}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
