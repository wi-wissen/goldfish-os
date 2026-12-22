#!/usr/bin/python3
"""Writes the newest releases into the website's install pages.

    python3 build/site-releases.py                 fills site/ (deploy-site.yml)
    python3 build/site-releases.py --releases FILE takes the releases from FILE
                                                   (JSON as the API answers it)
    python3 build/site-releases.py --site DIR      another copy of site/
    python3 build/site-releases.py --check         checks the choice of the
                                                   releases and that both pages
                                                   can be filled; no network,
                                                   writes nothing

The releases come from the GitHub API ("gh api", GH_TOKEN in the workflow),
of GITHUB_REPOSITORY or wi-wissen/goldfish-os. The tag alone decides, not
GitHub's mark "Pre-release": v3.1 is stable, v3.1-alpha1, -beta1 and -rc1 are
pre-releases, other tags are left out. The page shows the newest stable
release and, below it, the newest pre-release if it is newer than that
(v3.1-rc1 is older than v3.1). The browser asks nobody.

In the repository the pages have a link to all releases between the markers
<!-- releases --> and <!-- /releases -->; it is replaced in the deployed copy
only. Never commit the filled pages. Any failure ends with status 1, so that
nothing is deployed.
"""

import argparse
import html
import json
import os
import re
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPOSITORY = os.environ.get("GITHUB_REPOSITORY") or "wi-wissen/goldfish-os"
BLOCK = re.compile(r"( *)<!-- releases -->\n.*?<!-- /releases -->", re.S)
TAG = re.compile(r"v(\d+(?:\.\d+)*)(?:-(alpha|beta|rc)(\d*))?")
STAGES = ("alpha", "beta", "rc", None)

PAGES = {
    "install/index.html": {
        "stable": ("Stable", "Released for use in schools."),
        "pre": ("Pre-release", "New features, tested in virtual machines only."),
        "no_stable": "There is no stable release yet.",
        "download": "Download {tag}",
    },
    "de/install/index.html": {
        "stable": ("Stabil", "Für den Einsatz in der Schule freigegeben."),
        "pre": ("Vorabversion", "Neue Funktionen, nur in virtuellen Maschinen getestet."),
        "no_stable": "Eine stabile Version gibt es noch nicht.",
        "download": "{tag} herunterladen",
    },
}


def version(tag):
    """A key to sort release tags by, or None: v3.1-rc1 < v3.1 < v3.1.1."""
    m = TAG.fullmatch(tag)
    if not m:
        return None
    numbers = [int(n) for n in m[1].split(".")]
    while numbers and numbers[-1] == 0:  # v3.0 is v3
        numbers.pop()
    return numbers, STAGES.index(m[2]), int(m[3] or 0)


def choose(releases):
    """The newest stable release and the newest pre-release that is newer
    than it, each (tag, address) or None."""
    found = sorted((version(r["tag_name"]), r["tag_name"], r["html_url"])
                   for r in releases if not r["draft"] and version(r["tag_name"]))
    stable = [r for r in found if r[0][1] == STAGES.index(None)][-1:]
    pre = [r for r in found if r[0][1] != STAGES.index(None) and (not stable or r[0] > stable[0][0])][-1:]
    return (stable[0][1:] if stable else None), (pre[0][1:] if pre else None)


def render(text, stable, pre):
    lines = []
    for kind, release, button in (("stable", stable, "button-primary"), ("pre", pre, "button-outline")):
        if not release:
            continue
        name, note = text[kind]
        tag, url = (html.escape(value) for value in release)
        lines += [
            f'<div class="release release-{kind}">',
            f'  <div><h4>{name}</h4><p>{note}</p></div>',
            f'  <a class="button {button}" href="{url}">{text["download"].format(tag=tag)}</a>',
            '</div>',
        ]
    if not stable:
        lines.insert(0, f'<p>{text["no_stable"]}</p>')
    return lines


def fill(page, text, stable, pre):
    """The page with the releases between its markers."""
    if len(BLOCK.findall(page)) != 1:
        raise ValueError("the markers <!-- releases --> and <!-- /releases --> are not there exactly once")
    return BLOCK.sub(lambda m: "\n".join(
        m[1] + line for line in ["<!-- releases -->", *render(text, stable, pre), "<!-- /releases -->"]), page)


def fetch():
    result = subprocess.run(["gh", "api", "--paginate", "--slurp", f"repos/{REPOSITORY}/releases?per_page=100"],
                            stdout=subprocess.PIPE, check=True)
    return [release for page in json.loads(result.stdout) for release in page]


def check(site):
    def pick(*tags):
        releases = [{"tag_name": t, "html_url": f"https://example.org/{t}", "draft": t == "v9.9"} for t in tags]
        return tuple(r and r[0] for r in choose(releases))
    cases = [
        ((), (None, None)),
        (("v3.0-beta3", "v3.0-beta2", "v2.0-rc2"), (None, "v3.0-beta3")),
        (("v3.0-beta9", "v3.0-beta10", "v3.0-alpha11"), (None, "v3.0-beta10")),
        (("v3.0", "v3.0-rc1", "v3.0-beta3"), ("v3.0", None)),
        (("v3.0", "v3.1-beta1", "v3.0-rc1"), ("v3.0", "v3.1-beta1")),
        (("v3.0.1", "v3.1-beta1", "v3.0", "v3.1-rc1"), ("v3.0.1", "v3.1-rc1")),
        (("v3.9", "v3.10", "v3.10-rc1"), ("v3.10", None)),
        (("v3.0", "v9.9", "v4.0-test", "nightly"), ("v3.0", None)),  # v9.9: a draft
    ]
    for tags, expected in cases:
        if pick(*tags) != expected:
            raise ValueError(f"{tags}: chose {pick(*tags)}, expected {expected}")
    a, b = ("v3.0", "https://example.org/a"), ("v3.1-beta1", "https://example.org/b")
    for path, text in PAGES.items():
        with open(os.path.join(site, path), encoding="utf-8") as f:
            page = f.read()
        for stable, pre in ((a, b), (a, None), (None, b)):
            filled = fill(page, text, stable, pre)
            for release, note in ((stable, text["stable"][1]), (pre, text["pre"][1])):
                if (note in filled) != bool(release) or (release and f'href="{release[1]}"' not in filled):
                    raise ValueError(f"{path}: filled wrongly for {stable} and {pre}")
            if (text["no_stable"] in filled) == bool(stable):
                raise ValueError(f"{path}: the sentence about a missing stable release is wrong for {stable}")
    print("The install pages can be filled with the newest releases.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--releases")
    parser.add_argument("--site", default=os.path.join(REPO, "site"))
    args = parser.parse_args()
    if args.check:
        return check(args.site)
    if args.releases:
        with open(args.releases, encoding="utf-8") as f:
            releases = json.load(f)
    else:
        releases = fetch()
    stable, pre = choose(releases)
    print(f"Stable: {stable and stable[0]}, newer pre-release: {pre and pre[0]}")
    if not stable and not pre:
        raise ValueError(f"no release of {REPOSITORY} to show")
    for path, text in PAGES.items():
        path = os.path.join(args.site, path)
        with open(path, encoding="utf-8") as f:
            page = f.read()
        with open(path, "w", encoding="utf-8") as f:
            f.write(fill(page, text, stable, pre))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"site-releases.py: {error}")
