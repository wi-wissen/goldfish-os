#!/usr/bin/env python3
"""The groups of checks of run-test.sh (GOLDFISH_TEST_ONLY), read from the
script: which there are, and what a group uses that only another one makes.

    sections.py            the groups, one per line
    sections.py --shared   what a group takes from another group
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = re.compile(r"^if section (\w+); then$")
CLOSE = re.compile(r"^fi # section (\w+)$")
SOURCE = re.compile(r'^\s*source "\$here/([\w.-]+)"')
ASSIGNED = re.compile(r"(?:^|[;&|({]\s*|\b(?:local|export|readonly|declare(?: -\w+)?|for|read(?: -\w+)*)\s+|\s)([A-Za-z_]\w*)(?:\+?=|\[[^]]*\]=|(?= in ))")
READ = re.compile(r"\bread(?: -\w+)* ((?:[A-Za-z_]\w* ?)+)")
FUNCTION = re.compile(r"^\s*(\w+)\(\) *[{(]")
USED = re.compile(r"(?<!\\)\$\{?[#!]?([A-Za-z_]\w*)")
CALL = re.compile(r"(?:^\s*|[;|&({!]\s*)(?:(?:then|do|else|if|elif|until|while|!)\s+)*([a-z_]\w*)(?=[ ;)]|$)")
FILE = re.compile(r"\$(?:\{artifacts\}|artifacts)/([\w.-]+)")


def groups(path=os.path.join(HERE, "run-test.sh")):
    """{group: lines}; the group "" is what always runs."""
    found, stack = {"": []}, []
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            if match := OPEN.match(line):
                stack.append(match[1])
                found.setdefault(match[1], [])
            elif match := CLOSE.match(line):
                if match[1] in found:
                    assert stack and stack[-1] == match[1], f"{path}: {line} closes {stack}"
                    stack.pop()
            elif not line.lstrip().startswith("#"):
                found[stack[-1] if stack else ""].append(line)
                if match := SOURCE.match(line):
                    with open(os.path.join(HERE, match[1]), encoding="utf-8") as other:
                        found[stack[-1] if stack else ""] += [
                            text for text in other.read().splitlines() if not text.lstrip().startswith("#")]
    assert not stack, f"{path}: {stack} not closed"
    return found


def made(lines):
    names, functions, files = set(), set(), set()
    for line in lines:
        names |= set(ASSIGNED.findall(line))
        for match in READ.findall(line):
            names |= set(match.split())
        functions |= set(FUNCTION.findall(line))
        files |= set(FILE.findall(line))
    return names, functions, files


def shared(found=None):
    """[(group, what, groups that make it)]"""
    found = found or groups()
    makes = {group: made(lines) for group, lines in found.items()}
    result = []
    for group, lines in found.items():
        # Without a comment behind a command, and messages are no commands.
        used = {name for line in lines for name in USED.findall(line)}
        words = {name for line in lines for name in CALL.findall(re.sub(r'"(?:[^"$\\]|\\.)*"', '""', line))}
        for kind, wanted in ((0, used), (1, words)):
            for name in sorted(wanted - makes[group][kind] - makes[""][kind]):
                others = [other for other in found if other not in ("", group) and name in makes[other][kind]]
                if others:
                    result.append((group, name + ("()" if kind else ""), others))
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--shared"]:
        for group, name, others in shared():
            print(f"{group or 'always'}: {name} from {', '.join(others)}")
    else:
        print("\n".join(group for group in groups() if group))
