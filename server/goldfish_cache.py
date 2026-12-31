"""The caches of the school server feature (server/): a device with the role
"cache" ("Updates zwischenspeichern") keeps the system image and the apps
for the other devices. Shared by the service (goldfish-server), the device
side (goldfish-cache-client) and Device setup.

On the cache (root):

    zot     pull-through cache of the image's registry (sync extension,
            onDemand), on 127.0.0.1:47112 only (goldfish-cache-zot.container);
            it serves whatever tag a device asks for (the update channels
            :latest and :testing, fixed version tags), checks a tag against
            the registry at each request, and keeps a tag while devices
            pulled it in the last 30 days (retention "pulledWithin")
    nginx   HTTPS on port 47111 (goldfish-cache-nginx.container): /v2/ to
            zot, /flathub/, /flatpark/ and /source-ID/ a proxy_cache of the
            app sources (server/cache/nginx.conf). /source-ID/ is another
            source of an app in the school's list; ID stands for its address
            (source_path), and only a source of the cache's own app list
            has one, so no request can name an address

Both are Podman containers (quadlets shipped in the image, pinned by digest
in the image's containers.lock); their images are pulled when the role is
switched on, never before. State in /var/lib/goldfish-server/cache/, the
cached data in /var/cache/goldfish-server/.

The cache's own certificate on port 47111: Flatpak reads the summary of a
remote with its own HTTP code, which only trusts the system's trust store
(ostree's tls-ca-path is not used there), and bootc's registry client
checks the host name. So port 47111 has a certificate of its own, separate
from the device's identity certificate on port 47110: self-signed, not a
CA (basicConstraints CA:FALSE, extendedKeyUsage serverAuth), valid only
for the cache's own names (NAME.local, NAME) and its current IP addresses;
it is made again (same key) when they change. Its private key stays root's.
A device gets it over the pinned connection to port 47110 (GET /v1/cache),
so the identity fingerprint vouches for it. The device checks what the
certificate is valid for (checked_certificate): exactly one certificate of
the form above, for this cache's own names and addresses and nothing else.
Only then it puts exactly this certificate into its trust anchors (a p11-kit
object in /etc/pki/ca-trust/source/) and /etc/containers/certs.d/. As it is
no CA, it can vouch for nothing but the cache's own names.

The protocol additions (JSON, see goldfish_server.py for the rest):

    GET  /v1/cache            on a cache: {"name", "room", "port", "certificate"};
                              404 without the cache role
    POST /v1/caches/announce  on the school server, from a paired cache (token):
                              {"address", "fingerprint", "room", "name"} -> {"ok",
                              "approved"}; the school server asks the cache at that
                              address itself before it keeps the entry
    GET  /v1/caches           on the school server, for a paired device (token):
                              {"caches": [{"name", "address", "fingerprint", "room"}]},
                              only those the admin approved (Device setup, page Server)

Extra data (Flatpak's "extra-data": files an app downloads at installation
from the absolute URL in its signed commit, for example FlatPark's Concat
from GitHub; a remote's URL does not change it). On port 47111:

    GET  /extra-data/SHA256/NAME?uri=URL&size=BYTES

The cache fetches the file once from URL (https only, only below the
addresses where the apps of this image, or the apps the school installs on
the cache itself, have their files, public hosts only,
at most EXTRA_DATA_MAX bytes), keeps it only if its size and SHA-256 match the
request, and serves it from then on by SHA256 and NAME. nginx hands the
request to the fetcher on 127.0.0.1:47113 (part of goldfish-server), which
answers with X-Accel-Redirect to the stored file. Extra data and the app
cache together stay below max_size(): the space for a file is reserved
before its download, and the least recently used extra data goes only once
the new file is complete and checked. The cache needs no trust for this: the device puts the file
into Flatpak's local lookaside (FLATPAK_USER_DIR/extra-data/SHA256/NAME,
flatpak-dir.c, flatpak_dir_pull_extra_data_to_bytes), and Flatpak checks
size and SHA-256 against the signed commit (goldfish-cache-client
extra-data, goldfish-apps).
"""

import configparser
import contextlib
import glob
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
import urllib.parse

import goldfish_hosts
import goldfish_server as gs

CACHE_PORT = 47111
ZOT_PORT = 47112
FETCH_PORT = 47113                                    # the extra data fetcher, 127.0.0.1 only
EXTRA_DATA_MAX = 4 * 2 ** 30                          # bytes per extra data file

# --- On the cache (root) ------------------------------------------------------------------
CACHE_STATE = gs.STATE_DIR + "/cache"                 # configuration of the containers
SCHOOL_PUBLISHERS = CACHE_STATE + "/publishers.json"  # of the apps being installed on this cache
INSTALLED_APPS = "/var/lib/flatpak"
CACHE_TLS = gs.TLS_DIR                                # root only
CACHE_CERT = CACHE_TLS + "/cache.crt"
CACHE_KEY = CACHE_TLS + "/cache.key"
CACHE_DATA = "/var/cache/goldfish-server"
APPS_DATA = CACHE_DATA + "/apps"                      # nginx's proxy_cache
IMAGE_DATA = CACHE_DATA + "/image"                    # zot's storage
EXTRA_DATA = CACHE_DATA + "/extra-data"               # extra data: SHA256/NAME (root, world-readable)
ANDROID_DATA = CACHE_DATA + "/android"                # the tablets' apps (goldfish_android_cache.py)
CACHE_STATUS = gs.STATE_DIR + "/cache-status.json"    # world-readable: Device setup shows it
CACHES_ON_SERVER = gs.STATE_DIR + "/caches.json"      # on the school server: the announced caches (world-readable)
TEMPLATES = "/usr/share/goldfish-server/cache"
UNITS = ("goldfish-cache-zot.service", "goldfish-cache-nginx.service")
NGINX_UID = 101  # the user "nginx" of the nginx image: its workers write the app cache

# The app sources: remote name, origin URL, path on the cache.
SOURCES = (("flathub", "https://dl.flathub.org/repo/", "flathub"),
           ("flatpark", "https://dl.flatpark.org/", "flatpark"))
# The sources of the apps this device installs, world-readable: {"sources":
# [origin] of the signed ones in the app list, "remotes": {remote: origin} of
# the remotes that go through a cache} (goldfish-cache-client apps).
APP_SOURCES = "/var/lib/goldfish/app-sources.json"
# What may stand in nginx.conf as an origin.
ORIGIN_RE = re.compile(r"https://[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?(?::[0-9]{1,5})?/[A-Za-z0-9._~/%+@-]*")
# The registry and repository of the system image (IMAGE of school.env).
DEFAULT_IMAGE = "ghcr.io/wi-wissen/goldfish-os"

# --- On a device (root) -------------------------------------------------------------------
CACHES = gs.CLIENT_DIR + "/caches.json"               # root only: the caches this device trusts
DEVICE_CACHE_STATUS = "/var/lib/goldfish/cache-status.json"  # world-readable, no secrets
REGISTRIES_CONF = "/etc/containers/registries.conf.d/50-goldfish-cache.conf"
CERTS_D = "/etc/containers/certs.d"
# The trust anchors: one p11-kit object per cache. Fedora's update-ca-trust
# puts only anchors of the category "authority" into the TLS bundle, and a
# certificate that is no CA gets the category "other entry" when it lies
# in anchors/ as plain PEM; the p11-kit object names the category
# explicitly. The certificate itself stays CA:FALSE, so OpenSSL refuses it
# as the issuer of any other certificate.
ANCHORS = "/etc/pki/ca-trust/source"
ANCHOR_PREFIX = "goldfish-cache-"
ANCHOR_HEADER = ("[p11-kit-object-v1]\nclass: certificate\ncertificate-category: authority\n"
                 "trusted: true\n")


def write_text(path, text, mode=0o644):
    """Write PATH atomically; True if its content changed."""
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                os.chmod(path, mode)
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(path + ".new", mode)
    os.replace(path + ".new", path)
    return True


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def clean_origin(url):
    """The address of an app source as it is compared and written into
    nginx.conf (https, with a slash at the end), or "" if it cannot go
    through a cache."""
    url = str(url or "").strip().rstrip("/") + "/"
    return url if len(url) <= 500 and ORIGIN_RE.fullmatch(url) else ""


def source_path(origin):
    """The first part of the path of an app source on every cache."""
    for _remote, known, path in SOURCES:
        if origin == known:
            return path
    return "source-" + hashlib.sha256(origin.encode()).hexdigest()[:24]


def app_sources():
    """(origins of the school's list, {remote: origin}) of APP_SOURCES."""
    data = read_json(APP_SOURCES, {})
    data = data if isinstance(data, dict) else {}
    origins, remotes = data.get("sources"), data.get("remotes")
    return ([o for o in origins if isinstance(o, str) and o and o == clean_origin(o)] if isinstance(origins, list) else [],
            {r: o for r, o in remotes.items() if isinstance(o, str)} if isinstance(remotes, dict) else {})


def image_repository():
    """(registry, repository) of the system image, from IMAGE in school.env."""
    image = DEFAULT_IMAGE
    try:
        with open("/usr/share/goldfish/school.env", encoding="utf-8") as f:
            for line in f:
                if line.startswith("IMAGE="):
                    image = line.split("=", 1)[1].strip().strip('"').lower() or image
    except OSError:
        pass
    registry, _, repository = image.partition("/")
    return registry, repository


# --- The cache's certificate (port 47111) --------------------------------------------------

def own_names():
    """The names and addresses the cache's certificate is valid for."""
    host = socket.gethostname()
    names = [f"DNS:{host}.local", f"DNS:{host}"]
    try:
        result = subprocess.run(["ip", "-json", "address", "show", "scope", "global"],
                                capture_output=True, text=True, timeout=10)
        links = json.loads(result.stdout or "[]")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        links = []
    addresses = set()
    for link in links:
        if link.get("ifname", "").startswith(("podman", "veth", "docker")):
            continue
        for info in link.get("addr_info", []):
            try:
                address = ipaddress.ip_address(info.get("local", ""))
            except ValueError:
                continue
            # A device reaches a cache by its name or by its IPv4 address; it
            # cannot tell whose a public IPv6 address is (checked_certificate).
            if address.version == 4 or not address.is_global:
                addresses.add(str(address))
    return names + [f"IP:{a}" for a in sorted(addresses)]


def certificate_names(pem):
    """The subjectAltName entries of a certificate, as openssl prints them
    ("DNS:x", "IP:y"), sorted."""
    result = subprocess.run(["openssl", "x509", "-noout", "-ext", "subjectAltName"],
                            input=pem, capture_output=True, text=True)
    text = result.stdout.split("\n", 1)[1] if "\n" in result.stdout else ""
    names = []
    for item in text.replace("\n", ",").split(","):
        item = item.strip().replace("IP Address:", "IP:")
        if item:
            names.append(item)
    return sorted(names)


CERTIFICATE_RE = re.compile(r"\s*-----BEGIN CERTIFICATE-----[A-Za-z0-9+/=\s]+-----END CERTIFICATE-----\s*")
# A device name: one label, so that a cache cannot call itself like a website.
NAME_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# The extensions as openssl prints them.
KEY_USAGES = {"Digital Signature", "Key Encipherment", "Key Agreement"}


def current_addresses(address):
    """The IP addresses ADDRESS (a host name or an IP address) stands for now."""
    try:
        infos = socket.getaddrinfo(address, CACHE_PORT, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    return sorted({info[4][0].split("%")[0] for info in infos})


def checked_certificate(pem, name, addresses=()):
    """The certificate PEM of the cache NAME, written anew, if a device may
    trust it; ValueError (with the reason) if not. It must be exactly one
    certificate that is no CA (CA:FALSE, no certificate signing), is for TLS
    servers only (serverAuth) and is valid for nothing but NAME.local, NAME
    and the cache's addresses: one of ADDRESSES (those it is reached at) or
    another one of a private network."""
    if not isinstance(pem, str) or len(pem) > 64 * 1024 or not CERTIFICATE_RE.fullmatch(pem):
        raise ValueError("not exactly one certificate")
    name = str(name or "").strip().lower()
    if not NAME_RE.fullmatch(name):
        raise ValueError(f"{name[:80]!r} is no device name")

    def openssl(*args, text=pem):
        result = subprocess.run(["openssl", "x509", *args], input=text, capture_output=True, text=True)
        if result.returncode != 0:
            raise ValueError("not a readable certificate")
        return result.stdout

    # From here on only what openssl read, not what came with it.
    pem = openssl("-outform", "PEM")
    allowed_names = {f"{name}.local", name}
    # The common name counts for some programs too.
    subject = openssl("-noout", "-subject", "-nameopt", "RFC2253", text=pem).strip().partition("=")[2].strip()
    if subject.lower() not in {f"cn={n}" for n in allowed_names}:
        raise ValueError(f"its subject is {subject[:200]!r}")

    # Each extension: a line with its name, then its value indented by four.
    extensions, key = {}, None
    listing = openssl("-noout", "-ext", "basicConstraints,keyUsage,extendedKeyUsage,subjectAltName", text=pem)
    for line in listing.splitlines():
        if line.startswith("    ") and key:
            extensions[key][-1] += line.strip()
        elif line.startswith("X509v3 "):
            key = line[len("X509v3 "):].partition(":")[0]
            extensions.setdefault(key, []).append("")
    if extensions.get("Basic Constraints") != ["CA:FALSE"]:
        raise ValueError("it is a CA or does not say that it is none")
    if extensions.get("Extended Key Usage") != ["TLS Web Server Authentication"]:
        raise ValueError("it is not only for TLS servers")
    usages = extensions.get("Key Usage", [""])
    if len(usages) != 1 or not {u.strip() for u in usages[0].split(",")} <= KEY_USAGES:
        raise ValueError(f"its key usage is {', '.join(usages)[:200]!r}")

    if len(extensions.get("Subject Alternative Name", [])) != 1:
        raise ValueError("it names no host")
    names = [n.strip() for n in extensions["Subject Alternative Name"][0].split(",")]
    reached = set()
    for address in addresses:
        try:
            reached.add(ipaddress.ip_address(address))
        except ValueError:
            pass
    for entry in names:
        kind, _, value = entry.partition(":")
        if kind == "DNS" and value.lower() in allowed_names:
            continue
        if kind == "IP Address":
            try:
                address = ipaddress.ip_address(value)
            except ValueError:
                address = None
            if address in reached or (address is not None and not address.is_global and not address.is_loopback
                                      and not address.is_multicast and not address.is_unspecified):
                continue
        raise ValueError(f"it is also valid for {entry[:200]!r}")
    if not any(n.startswith("DNS:") for n in names):
        raise ValueError("it names no host")
    return pem


def ensure_cache_certificate():
    """The certificate of port 47111: made with a key of its own when the
    role is switched on, made again with the same key when the names or
    addresses change. Returns True if it changed."""
    os.makedirs(CACHE_TLS, mode=0o700, exist_ok=True)
    os.chmod(CACHE_TLS, 0o700)
    if not os.path.exists(CACHE_KEY):
        # The umask of openssl alone: that of this process belongs to all its threads.
        subprocess.run(["openssl", "genpkey", "-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:P-256",
                        "-out", CACHE_KEY + ".new"], check=True, capture_output=True, umask=0o077)
        os.replace(CACHE_KEY + ".new", CACHE_KEY)
    os.chmod(CACHE_KEY, 0o600)
    wanted = own_names()
    try:
        with open(CACHE_CERT, encoding="ascii") as f:
            if certificate_names(f.read()) == sorted(wanted):
                return False
    except OSError:
        pass
    subprocess.run(["openssl", "req", "-new", "-x509", "-key", CACHE_KEY, "-days", "36500",
                    "-subj", f"/CN={socket.gethostname()}.local",
                    "-addext", "subjectAltName=" + ",".join(wanted),
                    "-addext", "basicConstraints=critical,CA:FALSE",
                    "-addext", "keyUsage=critical,digitalSignature",
                    "-addext", "extendedKeyUsage=serverAuth",
                    "-out", CACHE_CERT + ".new"], check=True, capture_output=True, umask=0o077)
    os.chmod(CACHE_CERT + ".new", 0o644)
    os.replace(CACHE_CERT + ".new", CACHE_CERT)
    return True


def cache_certificate():
    with open(CACHE_CERT, encoding="ascii") as f:
        return f.read()


# --- The containers ----------------------------------------------------------------------

def resolver():
    """The name servers of the host for nginx (it resolves the origins at
    request time, so that it starts without internet)."""
    servers = []
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "nameserver":
                    try:
                        address = ipaddress.ip_address(parts[1].split("%")[0])
                    except ValueError:
                        continue
                    servers.append(f"[{address}]" if address.version == 6 else str(address))
    except OSError:
        pass
    return " ".join(servers) or "127.0.0.53"


def ipv6_available():
    try:
        socket.socket(socket.AF_INET6, socket.SOCK_STREAM).close()
        return True
    except OSError:
        return False


def max_size_gib():
    """At most half of the file system for the app cache and the extra data."""
    os.makedirs(CACHE_DATA, exist_ok=True)
    stat = os.statvfs(CACHE_DATA)
    return max(5, stat.f_blocks * stat.f_frsize // 2 // 2 ** 30)


def max_size():
    return f"{max_size_gib()}g"


def write_configs(templates=TEMPLATES):
    """nginx.conf and zot.json for the containers. Returns True if one changed."""
    os.makedirs(CACHE_STATE, mode=0o755, exist_ok=True)
    for path in (APPS_DATA, IMAGE_DATA):
        os.makedirs(path, mode=0o700, exist_ok=True)
    for path in (EXTRA_DATA, ANDROID_DATA):
        os.makedirs(path, mode=0o755, exist_ok=True)
    os.chown(APPS_DATA, NGINX_UID, NGINX_UID)
    os.chmod(CACHE_DATA, 0o755)
    with open(os.path.join(templates, "nginx.conf"), encoding="utf-8") as f:
        nginx = f.read()
    listen = f"listen {CACHE_PORT} ssl;" + (f"\n        listen [::]:{CACHE_PORT} ssl;" if ipv6_available() else "")
    origins = {path: origin for _remote, origin, path in SOURCES}
    origins.update((source_path(origin), origin) for origin in app_sources()[0])
    nginx = (nginx.replace("@RESOLVER@", resolver()).replace("@MAX_SIZE@", max_size())
             .replace("@LISTEN@", listen)
             .replace("@ORIGINS@", "\n".join(f'        {path} "{origin}";' for path, origin in origins.items())))
    registry, repository = image_repository()
    with open(os.path.join(templates, "zot.json"), encoding="utf-8") as f:
        zot = json.load(f)
    sync = zot["extensions"]["sync"]["registries"][0]
    sync["urls"] = [f"https://{registry}"]
    sync["content"] = [{"prefix": repository}]
    changed = write_text(CACHE_STATE + "/nginx.conf", nginx)
    changed |= write_text(CACHE_STATE + "/zot.json", json.dumps(zot, indent=2) + "\n")
    return changed


def systemctl(*args):
    return subprocess.run(["systemctl", *args], capture_output=True, text=True)


def start(log=print):
    """Switch the cache on: certificate, configuration, both containers
    (their images are pulled now if they are not there yet)."""
    cert_changed = ensure_cache_certificate()
    changed = write_configs() or cert_changed
    for unit in UNITS:
        active = systemctl("is-active", unit).stdout.strip() == "active"
        result = systemctl("restart" if changed and active else "start", "--no-block", unit)
        if result.returncode != 0:
            log(f"Could not start {unit}: {result.stderr.strip()}")
    log("Cache switched on (zot and nginx, port 47111).")


def refresh(log=print):
    """Periodically on the cache: a new certificate when the names or
    addresses changed (nginx is restarted for it)."""
    if ensure_cache_certificate():
        log("The cache's certificate was made again for new names or addresses.")
        systemctl("restart", "--no-block", "goldfish-cache-nginx.service")


def stop(log=print):
    """Switch the cache off; its data stays."""
    for unit in UNITS:
        systemctl("stop", "--no-block", unit)
    try:
        os.remove(CACHE_STATUS)
    except FileNotFoundError:
        pass


def disk_usage(path):
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_blocks * 512
            except OSError:
                pass
    return total


def write_status():
    """Used and free space of the cache, world-readable for Device setup."""
    os.makedirs(CACHE_DATA, exist_ok=True)
    stat = os.statvfs(CACHE_DATA)
    data = {"used": disk_usage(CACHE_DATA), "free": stat.f_bavail * stat.f_frsize,
            "image": disk_usage(IMAGE_DATA), "apps": disk_usage(APPS_DATA) + disk_usage(EXTRA_DATA) + disk_usage(ANDROID_DATA)}
    write_text(CACHE_STATUS, json.dumps(data) + "\n")
    return data


# --- On the cache: extra data ---------------------------------------------------------------

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def valid_extra_data_name(name):
    """The rule of Flatpak's lookaside: no empty name, ".", ".." or "/"."""
    return (bool(name) and name not in (".", "..") and "/" not in name and len(name) <= 255
            and not any(ord(c) < 32 or ord(c) == 127 for c in name))


def public_host(host):
    """True if every address of HOST is a public one (the fetcher never
    reaches the school's own network or the cache itself)."""
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return False
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%")[0])
        if not address.is_global:
            return False
    return bool(infos)


def check_source_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError(f"not an https URL: {url}")
    if not public_host(parts.hostname):
        raise ValueError(f"not a public host: {parts.hostname}")


def parse_extra_data(metadata):
    """[{"uri", "name", "checksum", "size"}] of the [Extra Data] in an
    app's METADATA (each further file's keys have the same suffix). The
    values are not checked. configparser.Error if it cannot be read."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    parser.read_string(metadata)
    if not parser.has_section("Extra Data"):
        return []
    group = parser["Extra Data"]
    return [{"uri": group[key], **{k: group.get(k + key[3:], "") for k in ("name", "checksum", "size")}}
            for key in group if key.startswith("uri")]


def publisher_address(url):
    """https://github.com/OWNER/PROJECT/ of a file somewhere below it (as
    extra_data_prefix in build/required-hosts.py); "" if it is not https."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        return ""
    return f"https://{parts.netloc}/" + "".join(f"{d}/" for d in parts.path.split("/")[1:-1][:2])


def school_publishers():
    """The same addresses for the apps that are installed on this cache, or
    being installed (goldfish-cache-client publishers). Only the admin's app
    list brings an app there, so a request alone cannot add an address."""
    known = read_json(SCHOOL_PUBLISHERS, [])
    addresses = {a for a in known if isinstance(a, str)} if isinstance(known, list) else set()
    for path in glob.glob(INSTALLED_APPS + "/app/*/*/*/active/metadata") \
            + glob.glob(INSTALLED_APPS + "/runtime/*/*/*/active/metadata"):
        try:
            with open(path, encoding="utf-8") as f:
                addresses |= {publisher_address(e["uri"]) for e in parse_extra_data(f.read())}
        except (OSError, ValueError, configparser.Error):
            continue
    return addresses - {""}


def check_publisher(url):
    """Extra data comes only from the publishers of the apps: a file's own
    address must lie below one the apps use (for GitHub the project).
    Returns the hosts a redirect may lead to: for the apps of this image
    those the build found (required-hosts.json), for an app the school
    added None, any public host (check_source_url)."""
    sources = [s for s in goldfish_hosts.load_sources() or [] if s.get("extra_data")]
    path = urllib.parse.unquote(urllib.parse.urlsplit(url).path)
    if not any(part in (".", "..") for part in re.split(r"[/\\]", path)):
        if any(url.startswith(prefix) for s in sources for prefix in s["extra_data"]):
            return {host["host"] for s in sources for host in s["hosts"]}
        if any(url.startswith(prefix) for prefix in school_publishers()):
            return None
    raise ValueError(f"no publisher of the apps: {url}")


def extra_data_path(sha256, name):
    return os.path.join(EXTRA_DATA, sha256, name)


def extra_data_files():
    """[(mtime, size, path)] of the stored extra data, oldest first."""
    files = []
    for root, _dirs, names in os.walk(EXTRA_DATA):
        for name in names:
            if name.startswith(".fetch-"):  # a download, see reserved_room
                continue
            path = os.path.join(root, name)
            try:
                stat = os.lstat(path)
            except OSError:
                continue
            files.append((stat.st_mtime, stat.st_blocks * 512, path))
    return sorted(files)


def android_files():
    """The same for the tablets' apps. What is known about them stays: it
    is small, and it names the files that are allowed."""
    try:
        names = [n for n in os.listdir(ANDROID_DATA) if not n.endswith(".json") and not n.startswith(".fetch-")]
    except OSError:
        return []
    files = []
    for name in names:
        try:
            stat = os.lstat(os.path.join(ANDROID_DATA, name))
        except OSError:
            continue
        if stat.st_size > 2 ** 20:
            files.append((stat.st_mtime, stat.st_blocks * 512, os.path.join(ANDROID_DATA, name)))
    return files


ROOM = threading.RLock()  # one download after the other reserves and takes its place
RESERVED = {}             # {download: bytes} of the downloads that run


@contextlib.contextmanager
def reserved_room(size):
    """Space for a download of SIZE bytes, before it starts: all running
    downloads and the app cache together fit below max_size(), and the disk
    has the space now, as nothing is removed for a file that is not here and
    checked yet. ValueError if there is no room."""
    download = object()
    with ROOM:
        stat = os.statvfs(CACHE_DATA)
        waiting = sum(RESERVED.values()) + size
        if (disk_usage(APPS_DATA) + waiting > max_size_gib() * 2 ** 30
                or waiting >= stat.f_bavail * stat.f_frsize):
            raise ValueError("no room in the cache")
        RESERVED[download] = size
    try:
        yield
    finally:
        with ROOM:
            del RESERVED[download]


def keep_download(temporary, path, log=print):
    """Move the complete and checked download TEMPORARY to PATH. Only now
    the least recently used extra data and tablets' apps go, until
    everything fits below max_size() together with the app cache."""
    with ROOM:
        size = os.lstat(temporary).st_blocks * 512
        limit = max_size_gib() * 2 ** 30
        files = sorted(extra_data_files() + android_files())
        apps = disk_usage(APPS_DATA)  # may have grown during the download
        if apps + size > limit:
            raise ValueError("no room in the cache")
        used = apps + sum(f[1] for f in files)
        for _mtime, blocks, old in files:
            if used + size <= limit:
                break
            try:
                os.remove(old)
            except FileNotFoundError:
                pass
            if os.path.dirname(old) != ANDROID_DATA:
                try:
                    os.rmdir(os.path.dirname(old))
                except OSError:
                    pass
            used -= blocks
            log(f"Removed to make room: {old}")
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)


def fetch_extra_data(sha256, name, url, size, log=print):
    """Download URL into the store as SHA256/NAME; keep it only if it has
    SIZE bytes and that SHA-256. Raises ValueError or OSError."""
    import ssl
    import urllib.request

    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if redirects is not None and urllib.parse.urlsplit(newurl).netloc not in redirects:
                raise ValueError(f"redirect to an unknown host: {newurl}")
            check_source_url(newurl)
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    redirects = check_publisher(url)
    check_source_url(url)
    directory = os.path.join(EXTRA_DATA, sha256)
    os.makedirs(directory, mode=0o755, exist_ok=True)
    temporary = os.path.join(directory, f".fetch-{os.getpid()}-{threading.get_ident()}")
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ssl.create_default_context()), Redirects())
    request = urllib.request.Request(url, headers={"User-Agent": "goldfish-os"})
    digest = hashlib.sha256()
    received = 0
    try:
        with reserved_room(size), opener.open(request, timeout=60) as response, open(temporary, "wb") as f:
            if response.headers.get("Content-Length") not in (None, str(size)):
                raise ValueError(f"{url} has {response.headers['Content-Length']} bytes, not {size}")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                received += len(chunk)
                if received > size:
                    raise ValueError(f"{url} is larger than {size} bytes")
                digest.update(chunk)
                f.write(chunk)
            f.flush()
            if received != size:
                raise ValueError(f"{url} has {received} bytes, not {size}")
            if digest.hexdigest() != sha256:
                raise ValueError(f"{url} has the SHA-256 {digest.hexdigest()}, not {sha256}")
            keep_download(temporary, extra_data_path(sha256, name), log)
    finally:
        try:
            os.remove(temporary)
        except FileNotFoundError:
            pass
        try:
            os.rmdir(directory)  # only if empty (the fetch failed)
        except OSError:
            pass
    log(f"Extra data {name} ({sha256[:12]}) fetched from {urllib.parse.urlsplit(url).hostname}: {size} bytes")


def start_extra_data_fetcher(log=print):
    """The fetcher behind nginx's /extra-data/ (127.0.0.1:FETCH_PORT), in
    a thread of goldfish-server. Answers with X-Accel-Redirect to the stored
    file, after fetching it if it is not there yet."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    locks = {}
    locks_lock = threading.Lock()

    class Fetcher(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def fail(self, code, text):
            log(f"Extra data {self.path.split('?')[0]}: {text}")
            body = (text + "\n").encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parts = urllib.parse.urlsplit(self.path)
            pieces = parts.path.split("/")
            if len(pieces) != 4 or pieces[1] != "extra-data":
                return self.fail(404, "not found")
            sha256, name = pieces[2], urllib.parse.unquote(pieces[3])
            if not SHA256_RE.match(sha256) or not valid_extra_data_name(name):
                return self.fail(404, "not found")
            query = urllib.parse.parse_qs(parts.query)
            path = extra_data_path(sha256, name)
            with locks_lock:
                lock = locks.setdefault(sha256 + "/" + name, threading.Lock())
            with lock:
                if not os.path.isfile(path):
                    try:
                        url = query["uri"][0]
                        size = int(query["size"][0])
                    except (KeyError, IndexError, ValueError):
                        return self.fail(404, "not in the cache (no uri and size given)")
                    if not 0 < size <= EXTRA_DATA_MAX:
                        return self.fail(404, f"size {size} not allowed")
                    try:
                        fetch_extra_data(sha256, name, url, size, log)
                    except (OSError, ValueError) as error:
                        return self.fail(502, f"could not fetch: {error}")
                now = time.time()
                os.utime(path, (now, now))  # least recently used goes first
            self.send_response(200)
            self.send_header("X-Accel-Redirect", f"/extra-data-files/{sha256}/{urllib.parse.quote(name)}")
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_HEAD = do_GET

    os.makedirs(EXTRA_DATA, mode=0o755, exist_ok=True)
    for root, _dirs, names in os.walk(EXTRA_DATA):
        for name in names:
            if name.startswith(".fetch-"):  # of a download the last stop cut off
                os.remove(os.path.join(root, name))
    server = ThreadingHTTPServer(("127.0.0.1", FETCH_PORT), Fetcher)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log(f"Extra data fetcher on 127.0.0.1:{FETCH_PORT}.")
    return server


# --- On the school server: the list of caches -----------------------------------------------

def announced_caches():
    """{device id: entry} of every cache that announced itself."""
    data = read_json(CACHES_ON_SERVER, {})
    return data if isinstance(data, dict) else {}


def approved_caches():
    """Those of them the admin approved: only they are handed out."""
    return {device: entry for device, entry in announced_caches().items()
            if isinstance(entry, dict) and entry.get("approved") is True and clean_entry(entry)}


@contextlib.contextmanager
def changed_caches():
    """The announced caches to change. The service and the admin's helper
    both write them, one after the other."""
    os.makedirs(os.path.dirname(CACHES_ON_SERVER), mode=0o755, exist_ok=True)
    with open(CACHES_ON_SERVER + ".lock", "w", encoding="ascii") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = announced_caches()
        yield data
        write_text(CACHES_ON_SERVER, json.dumps(data, indent=1) + "\n")


def announce(device_id, entry):
    """Keep a cache that announced itself (a paired device): checked by
    the caller. ENTRY: name, address, fingerprint, room. A new one waits for
    the admin's approval; an approval holds for this device with this name,
    address and certificate. Returns True if the cache is approved."""
    entry = {key: entry.get(key, "") for key in ("name", "address", "fingerprint", "room")}
    with changed_caches() as data:
        old = data.get(device_id)
        entry["approved"] = isinstance(old, dict) and old.get("approved") is True and all(
            old.get(key) == entry[key] for key in ("name", "address", "fingerprint"))
        data[device_id] = entry
    return entry["approved"]


def approve(device_id, fingerprint, approved=True):
    """The admin approves the cache with FINGERPRINT that the device
    DEVICE_ID announced, or takes the approval back. Returns its entry, or
    None if the device announced no such cache."""
    with changed_caches() as data:
        entry = data.get(device_id)
        if not isinstance(entry, dict) or entry.get("fingerprint") != gs.normal_fingerprint(fingerprint):
            return None
        entry["approved"] = approved
        return dict(entry)


def withdraw(device_id):
    """The device is no cache any more: its entry goes, with the approval."""
    if device_id in announced_caches():
        with changed_caches() as data:
            data.pop(device_id, None)


def clean_entry(data):
    """A cache entry as the school server keeps and hands it out."""
    if not isinstance(data, dict):
        return None
    entry = {}
    for key in ("name", "address", "fingerprint", "room"):
        value = data.get(key, "")
        if not isinstance(value, str):
            return None
        entry[key] = "".join(ch for ch in value if ch.isprintable())[:200]
    entry["fingerprint"] = gs.normal_fingerprint(entry["fingerprint"])
    if not re.fullmatch(r"[0-9a-f]{64}", entry["fingerprint"]) or not entry["address"]:
        return None
    entry["room"] = entry["room"].strip().lower()
    return entry


# --- On a device: order, trust and the files for bootc ----------------------------------------

def ordered(caches, room):
    """The caches in the order a device uses them: its own room first,
    then the others (by name)."""
    room = (room or "").strip().lower()
    return sorted(caches, key=lambda c: (not (room and c.get("room") == room), c.get("name", ""), c["address"]))


def host_port(address):
    host = address
    try:
        if ipaddress.ip_address(address).version == 6:
            host = f"[{address}]"
    except ValueError:
        pass
    return f"{host}:{CACHE_PORT}"


def anchor_name(cache):
    return f"{ANCHOR_PREFIX}{cache['fingerprint'][:16]}.p11-kit"


def apply_trust(caches, registry, repository, log=print):
    """Write what makes bootc and Flatpak use the caches: the trust
    anchors (exactly each cache's own certificate), the certificates for
    containers (certs.d/HOST:47111/ca.crt) and the registries.conf.d file
    naming the caches as mirrors of the image's repository in this order.
    Removes what belongs to caches no longer in CACHES. A certificate that
    is valid for more than its cache is taken out of CACHES (checked_certificate).
    Returns True if the trust store changed."""
    usable = []
    for cache in caches:
        if not cache.get("certificate"):
            continue
        try:
            certificate = checked_certificate(cache["certificate"], cache.get("name"), cache.get("addresses") or ())
        except ValueError as error:
            log(f"Cache {cache.get('name')} not used: its certificate for port {CACHE_PORT} is refused: {error}.")
            del cache["certificate"]
            continue
        usable.append(dict(cache, certificate=certificate))
    anchors_changed = False
    wanted_anchors = set()
    os.makedirs(ANCHORS, exist_ok=True)
    for cache in usable:
        name = anchor_name(cache)
        wanted_anchors.add(name)
        anchors_changed |= write_text(os.path.join(ANCHORS, name), ANCHOR_HEADER + cache["certificate"])
    for name in os.listdir(ANCHORS):
        if name.startswith(ANCHOR_PREFIX) and name not in wanted_anchors:
            os.remove(os.path.join(ANCHORS, name))
            anchors_changed = True
            log(f"Removed the trust anchor {name}.")
    if anchors_changed:
        subprocess.run(["update-ca-trust", "extract"], check=False)

    # Certificates for bootc (containers/image), one directory per cache.
    wanted_dirs = set()
    os.makedirs(CERTS_D, exist_ok=True)
    for cache in usable:
        directory = os.path.join(CERTS_D, host_port(cache["address"]))
        wanted_dirs.add(directory)
        write_text(os.path.join(directory, "ca.crt"), cache["certificate"])
        write_text(os.path.join(directory, ".goldfish-cache"), cache["fingerprint"] + "\n")
    for name in os.listdir(CERTS_D):
        directory = os.path.join(CERTS_D, name)
        if os.path.exists(os.path.join(directory, ".goldfish-cache")) and directory not in wanted_dirs:
            shutil.rmtree(directory, ignore_errors=True)

    if usable:
        mirrors = "".join(f'\n[[registry.mirror]]\nlocation = "{host_port(c["address"])}/{repository}"\n'
                          for c in usable)
        text = (f"# Written by goldfish-cache-client: the school's caches in the order this device\n"
                f"# uses them (its own room first); bootc falls back to the registry.\n"
                f'[[registry]]\nprefix = "{registry}/{repository}"\nlocation = "{registry}/{repository}"\n'
                + mirrors)
        write_text(REGISTRIES_CONF, text)
    else:
        try:
            os.remove(REGISTRIES_CONF)
        except FileNotFoundError:
            pass
    return anchors_changed


def tls_context(certificate):
    """A client context that trusts exactly CERTIFICATE (with host name
    check), for asking a cache whether it answers."""
    import ssl
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_verify_locations(cadata=certificate)
    return context


def answers(cache, timeout=4):
    """True if the cache's nginx answers on port 47111 with its certificate."""
    import http.client
    if not cache.get("certificate"):
        return False
    host = cache["address"]
    connection = http.client.HTTPSConnection(host, CACHE_PORT, timeout=timeout,
                                             context=tls_context(cache["certificate"]))
    try:
        connection.request("GET", "/status")
        response = connection.getresponse()
        return response.status == 200 and response.read(64).startswith(b"goldfish-cache")
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()

