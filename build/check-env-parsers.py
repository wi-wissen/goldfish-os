#!/usr/bin/python3
"""Checks that the two readers of KEY=value files agree on the same examples:
the shell helper env-value (used by the build, the workflows and
goldfish-update) and parse_env_text in goldfish_common.py (used by the Python
tools and for goldfish.env from the installer stick). Run by
build/30-system.sh; the build fails if a reader gives an unexpected value.

    check-env-parsers.py ENV_VALUE_SCRIPT GOLDFISH_LIB_DIR
"""

import os
import subprocess
import sys
import tempfile

env_value, lib_dir = sys.argv[1], sys.argv[2]
sys.path.insert(0, lib_dir)
from goldfish_common import parse_env_text, read_env_file  # noqa: E402

# A file as a teacher might write it on Windows: byte order mark, CRLF line
# ends, quotes, comments.
EXAMPLE = (
    "﻿# School configuration\r\n"
    "PLAIN=de,en\r\n"
    "DOUBLE=\"Goldfish OS\"\r\n"
    "SINGLE='it is \"quoted\"'\r\n"
    "COMMENT=3h # every three hours\r\n"
    "QUOTED_COMMENT=\"a # b\" # comment\r\n"
    "HASH_INSIDE=abc#1\r\n"
    "INNER_QUOTE=\"pa\"ss\"\r\n"
    "UNCLOSED=\"open\r\n"
    "  SPACES = value with spaces  \r\n"
    "EMPTY=\r\n"
    "EMPTY_QUOTES=\"\"\r\n"
    "TWICE=first\r\n"
    "TWICE=second\r\n"
    "   # INDENTED_COMMENT=x\r\n"
    "LAST=no line end"
)
EXPECTED = {
    "PLAIN": "de,en",
    "DOUBLE": "Goldfish OS",
    "SINGLE": 'it is "quoted"',
    "COMMENT": "3h",
    "QUOTED_COMMENT": "a # b",
    "HASH_INSIDE": "abc#1",
    "INNER_QUOTE": 'pa"ss',
    "UNCLOSED": '"open',
    "SPACES": "value with spaces",
    "EMPTY": "",
    "EMPTY_QUOTES": "",
    "TWICE": "second",
    "INDENTED_COMMENT": "",
    "MISSING": "",
    "LAST": "no line end",
}

errors = []
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "example.env")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(EXAMPLE)
    python_values = read_env_file(path)
    for key, expected in EXPECTED.items():
        shell_value = subprocess.run(["bash", env_value, path, key], check=True,
                                     capture_output=True, text=True).stdout.rstrip("\n")
        for reader, value in (("env-value", shell_value),
                              ("parse_env_text", python_values.get(key, ""))):
            if value != expected:
                errors.append(f"{reader}: {key} is {value!r}, expected {expected!r}")

    # A goldfish.env saved by an older Windows editor in code page 1252.
    with open(path, "wb") as f:
        f.write("ROOM=Bücherei\r\n".encode("cp1252"))
    if read_env_file(path).get("ROOM") != "Bücherei":
        errors.append("parse_env_text: a cp1252 file is not read correctly")

if parse_env_text("A=1\nA=2").get("A") != "2":
    errors.append("parse_env_text: the last line of a key does not count")

if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print(f"Both readers of KEY=value files agree on {len(EXPECTED)} examples.")
