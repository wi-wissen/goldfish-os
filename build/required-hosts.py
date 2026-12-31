#!/usr/bin/env python3
"""Writes the list of sources a device needs on the internet, with their
hosts, as JSON (see system/usr/lib/goldfish/goldfish_hosts.py, which checks
them on the device and in the installer). Everything comes from config/, so
a school that changes IMAGE or the app list needs to change nothing else:

- the image registry: the host of IMAGE (school.env), and the host it sends
  the image layers to (asked from the registry for IMAGE:latest; for
  ghcr.io that is pkg-containers.githubusercontent.com);
- Flathub: the host of the Url in flathub.flatpakrepo; it serves the apps of
  flatpaks.list and the runtimes of every app whose .flatpakref names it as
  RuntimeRepo;
- every other source: the host of the Url of a .flatpakref (one source per
  host, with all apps from it);
- the hosts an app downloads extra files from at installation (Flatpak's
  "extra data"), and the hosts these URLs redirect to, added to the app's
  source; and under "extra_data" the addresses below which the apps have
  these files (host and the first two parts of the path, for GitHub the
  project): only from there a cache of the school server feature fetches
  them (server/goldfish_cache.py).

Each host gets one URL and the HTTP status it answered with now (requests
do not follow redirects), so that the check can tell a block page from the
normal answer.

    required-hosts.py SCHOOL_ENV FLATHUB_REPO FLATPAKREFS_DIR EXTRA_DATA_TSV ENTRY...

EXTRA_DATA_TSV: lines "app ID<TAB>URL" (build/70-apps.sh reads them from
the apps' metadata). Fails if a host does not answer.
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "system/usr/lib/goldfish"))
sys.path.insert(0, "/ctx/system/usr/lib/goldfish")
from goldfish_common import read_env_file  # noqa: E402


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def ask(url, headers=None):
    """(HTTP status, Location header, body) of a GET without redirects."""
    request = urllib.request.Request(url, headers={"User-Agent": "goldfish-os-build", **(headers or {})})
    for attempt in range(4):
        try:
            with OPENER.open(request, timeout=30) as response:
                return response.status, response.headers.get("Location"), response.read(65536)
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get("Location"), error.read(65536)
        except (urllib.error.URLError, OSError) as error:
            last = error
    raise SystemExit(f"required-hosts: {url} does not answer: {last}")


def host_of(url):
    return urllib.parse.urlsplit(url).hostname or ""


def keyfile_values(path, group):
    values, current = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("["):
                current = line.strip("[]")
            elif current == group and "=" in line:
                key, value = line.split("=", 1)
                values.setdefault(key.strip(), value.strip())
    return values


def host_entry(url):
    status, _, _ = ask(url)
    return {"host": host_of(url), "url": url, "expect": status}


def redirect_hosts(url):
    """The entries for URL and for every host its redirects lead to (asked
    at their root: the redirect URLs themselves are often signed for a short
    time only)."""
    entries = []
    for _ in range(6):
        status, location, _ = ask(url)
        host = host_of(url)
        if host not in [e["host"] for e in entries]:
            if not entries:
                entries.append({"host": host, "url": url, "expect": status})
            else:
                entries.append(host_entry(f"https://{host}/"))
        if status not in (301, 302, 303, 307, 308) or not location:
            break
        url = urllib.parse.urljoin(url, location)
    return entries


def extra_data_prefix(url):
    """https://github.com/OWNER/PROJECT/ of a file somewhere below it: a new
    version of the app has another path there. For shorter paths the
    directory of the file."""
    parts = urllib.parse.urlsplit(url)
    directories = parts.path.split("/")[1:-1][:2]
    return f"https://{host_of(url)}/" + "".join(f"{d}/" for d in directories)


def registry_hosts(image):
    """The registry of IMAGE and the host it serves the image layers from."""
    registry, _, repository = image.partition("/")
    entries = [host_entry(f"https://{registry}/v2/")]
    try:
        status, _, body = ask(f"https://{registry}/token?scope=repository:{repository}:pull")
        token = json.loads(body).get("token", "") if status == 200 else ""
        auth = {"Authorization": f"Bearer {token}"} if token else {}
        accept = ("application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, "
                  "application/vnd.docker.distribution.manifest.v2+json")
        status, _, body = ask(f"https://{registry}/v2/{repository}/manifests/latest", {**auth, "Accept": accept})
        manifest = json.loads(body)
        if "manifests" in manifest:  # an index: take the first image
            digest = manifest["manifests"][0]["digest"]
            status, _, body = ask(f"https://{registry}/v2/{repository}/manifests/{digest}", {**auth, "Accept": accept})
            manifest = json.loads(body)
        layer = min(manifest["layers"], key=lambda layer: layer.get("size", 0))["digest"]
        status, location, _ = ask(f"https://{registry}/v2/{repository}/blobs/{layer}", auth)
        if location and host_of(location) and host_of(location) != registry:
            blob_host = host_of(location)
            entries.append(host_entry(f"https://{blob_host}/"))
    except (ValueError, KeyError, IndexError, SystemExit) as error:
        # The first build of a fork: the image does not exist yet (or is
        # not public). The layers' host is added by a later build.
        print(f"::warning::required-hosts: could not find the host of the image layers of {image}: {error}",
              file=sys.stderr)
    return entries


def main(school_env, flathub_repo, refs_dir, extra_tsv, *entries):
    image = read_env_file(school_env).get("IMAGE", "").lower()
    if not image:
        raise SystemExit("required-hosts: IMAGE is not set in school.env")
    sources = [{"name": image.split("/")[0], "role": "image", "apps": [], "hosts": registry_hosts(image)}]

    flathub = keyfile_values(flathub_repo, "Flatpak Repo")
    flathub_url = flathub["Url"].rstrip("/") + "/"
    flathub_source = {"name": flathub.get("Title") or host_of(flathub_url), "role": "apps", "apps": [],
                      "hosts": [host_entry(flathub_url + "config")]}
    sources.append(flathub_source)
    by_app = {}
    for entry in entries:
        if "://" not in entry:
            flathub_source["apps"].append(entry)
            by_app[entry] = flathub_source
            continue
        ref = keyfile_values(os.path.join(refs_dir, entry.rsplit("/", 1)[-1]), "Flatpak Ref")
        url = ref["Url"].rstrip("/") + "/"
        source = next((s for s in sources if s["role"] == "apps" and s is not flathub_source
                       and s["name"] == host_of(url)), None)
        if source is None:
            source = {"name": host_of(url), "role": "apps", "apps": [], "hosts": [host_entry(url + "config")]}
            sources.append(source)
        source["apps"].append(ref["Name"])
        by_app[ref["Name"]] = source
        # Its runtime comes from Flathub.
        if ref.get("RuntimeRepo") and host_of(ref["RuntimeRepo"]) == host_of(flathub_url):
            flathub_source["apps"].append(ref["Name"])

    with open(extra_tsv, encoding="utf-8") as f:
        for line in f:
            if "\t" not in line:
                continue
            app_id, url = line.rstrip("\n").split("\t", 1)
            source = by_app.get(app_id)
            if source is None:
                continue
            prefix = extra_data_prefix(url)
            if prefix not in source.setdefault("extra_data", []):
                source["extra_data"].append(prefix)
            for host in redirect_hosts(url):
                if host["host"] not in [h["host"] for h in source["hosts"]]:
                    source["hosts"].append(host)

    json.dump({"sources": sources}, sys.stdout, indent=2, ensure_ascii=False)
    print()
    for source in sources:
        print(f"{source['name']} ({source['role']}, {len(source['apps'])} apps): "
              + ", ".join(f"{h['host']} {h['expect']}" for h in source["hosts"]), file=sys.stderr)


if __name__ == "__main__":
    if len(sys.argv) < 5:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    main(*sys.argv[1:])
