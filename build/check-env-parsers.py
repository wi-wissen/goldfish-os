#!/usr/bin/python3
"""Checks that the two readers of KEY=value files agree on the same examples:
the shell helper env-value (used by the build, the workflows and
goldfish-update) and parse_env_text in goldfish_common.py (used by the Python
tools, the one-time conversion of device.env and goldfish.env of version 1). Run by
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

# Cases where the two readers used to differ: other encodings, no-break
# spaces and characters that Python would otherwise treat as line ends.
EXTRA_CASES = [
    # (description, file content as bytes, {key: expected value})
    ("code page 1252", "ROOM=Bücherei\r\nSSID=\"Café 1\"\r\n".encode("cp1252"),
     {"ROOM": "Bücherei", "SSID": "Café 1"}),
    ("code page 1252 with an unused byte", b"A=x\x81y\nB=\x80\n",
     {"A": "xy", "B": "€"}),
    ("no-break spaces", "\u00a0NBSP\u00a0=\u00a0de\u00a0\nNBSP_COMMENT=3h\u00a0# x\n"
     "NBSP_QUOTED=\"\u00a0a\u00a0\"\n".encode(),
     {"NBSP": "de", "NBSP_COMMENT": "3h", "NBSP_QUOTED": " a "}),
    ("old Mac line ends (a lone carriage return is no line end)", b"A=1\rB=2\r\n",
     {"A": "1\rB=2", "B": ""}),
    ("characters that are no line ends",
     "A=x\u2028B=1\nC=y\x0bD=2\nE=z\x1cF=3\nG=w\u0085H=4\n".encode(),
     {"A": "x\u2028B=1", "B": "", "C": "y\x0bD=2", "D": "", "E": "z\x1cF=3", "F": "",
      "G": "w\u0085H=4", "H": ""}),
    ("vertical tab and form feed are no spaces", b"A=\x0bv\nB=f\x0c\n",
     {"A": "\x0bv", "B": "f\x0c"}),
]


def shell_value(path, key, locale):
    """The value env-value prints, run with the given locale."""
    result = subprocess.run(["bash", env_value, path, key], check=True, capture_output=True,
                            env=dict(os.environ, LC_ALL=locale))
    return result.stdout.decode("utf-8", errors="replace").removesuffix("\n")


# The shell reader must give the same answer whatever the locale is.
LOCALES = ["C", "C.UTF-8"]

errors = []
cases = 0
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "example.env")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(EXAMPLE)
    python_values = read_env_file(path)
    for key, expected in EXPECTED.items():
        cases += 1
        readers = [("parse_env_text", python_values.get(key, ""))]
        readers += [(f"env-value (LC_ALL={loc})", shell_value(path, key, loc)) for loc in LOCALES]
        for reader, value in readers:
            if value != expected:
                errors.append(f"{reader}: {key} is {value!r}, expected {expected!r}")

    for description, content, expected_values in EXTRA_CASES:
        with open(path, "wb") as f:
            f.write(content)
        python_values = read_env_file(path)
        for key, expected in expected_values.items():
            cases += 1
            readers = [("parse_env_text", python_values.get(key, ""))]
            readers += [(f"env-value (LC_ALL={loc})", shell_value(path, key, loc))
                        for loc in LOCALES]
            for reader, value in readers:
                if value != expected:
                    errors.append(f"{description}: {reader}: {key} is {value!r}, "
                                  f"expected {expected!r}")

if parse_env_text("A=1\nA=2").get("A") != "2":
    errors.append("parse_env_text: the last line of a key does not count")

if errors:
    print("\n".join(errors), file=sys.stderr)
    sys.exit(1)
print(f"Both readers of KEY=value files agree on {cases} examples.")
