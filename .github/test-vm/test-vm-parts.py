#!/usr/bin/env python3
"""Checks that the parts of "Test image in VM" (test-vm.yml) have every group of checks of run-test.sh, each once.

A group that is in no part would never run after an image build, and nothing else would say so.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "run-test.sh"), encoding="utf-8") as file:
    groups = set(re.findall(r"^if section ([a-z]+); then", file.read(), re.M))
with open(os.path.join(HERE, "../workflows/test-vm.yml"), encoding="utf-8") as file:
    workflow = file.read()
table = re.search(r"GOLDFISH_TEST_ONLY: >-\n\s*\$\{\{ fromJSON\('(\{.*?\})'\)", workflow, re.S)
parts = json.loads(table[1]) if table else {}
default = re.search(r"\|\| '\[([^]]*)\]'\) \}\}", workflow)
in_parts = [group for names in parts.values() for group in names.split(",")]
if not groups or not default or not parts:
    sys.exit("test-vm-parts.py: run-test.sh or test-vm.yml is not written as this check expects")
if sorted(in_parts) != sorted(groups):
    sys.exit(f"groups of run-test.sh: {sorted(groups)}\ngroups in test-vm.yml: {sorted(in_parts)}")
if sorted(re.findall(r"\w+", default[1])) != sorted(parts):
    sys.exit(f"parts that run: {default[1]}, parts with groups: {sorted(parts)}")
print(f"{len(groups)} groups in {len(parts)} parts, each once")
