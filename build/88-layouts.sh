#!/usr/bin/env bash
# The two desktop layouts of Goldfish OS (SPEC "Desktop", "Layouts") and what
# both share:
#
# - Dash to Dock and Blur my Shell for the layout "dock" (Dash to Panel and
#   ArcMenu of the layout "taskbar" are installed by build/50-desktop.sh),
# - Tiling Assistant (Ubuntu's maintained extension) in both layouts,
# - GNOME Sushi, the preview of a file in Files with the space bar,
# - the layouts themselves, config/dconf/layouts/, in /usr/share/goldfish/
#   layouts/: goldfish-apply-setup --boot writes the one a device's
#   desktop.json chooses into the dconf database goldfish-layout of the
#   shared account (see system/etc/dconf/profile/schule).
#
# Runs after the optional parts (build/85-netdrives.sh, 86-classroom.sh),
# which add their own extensions to the list of config/dconf/local.d/: both
# layouts get them too. The fast VM test runs it on the published image too
# (.github/test-vm/overlay.sh).
set -euo pipefail

# --- Packages ----------------------------------------------------------------

# All come from Fedora. Fedora's Tiling Assistant is the one Ubuntu
# maintains (https://github.com/ubuntu/Tiling-Assistant).
dnf5 install -y gnome-shell-extension-dash-to-dock gnome-shell-extension-blur-my-shell \
    gnome-shell-extension-tiling-assistant sushi
# The extensions' settings schemas are in /usr/share/glib-2.0/schemas.
glib-compile-schemas --strict /usr/share/glib-2.0/schemas

# GNOME Shell does not load an extension whose metadata does not name the
# running Shell version: fail here instead (see build/50-desktop.sh).
shell_major=$(rpm -q --queryformat '%{VERSION}' gnome-shell | cut -d . -f 1)
for uuid in dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx tiling-assistant@leleat-on-github; do
    python3 - "/usr/share/gnome-shell/extensions/${uuid}/metadata.json" "$uuid" "$shell_major" <<'PY'
import json, sys
path, uuid, shell = sys.argv[1:]
meta = json.load(open(path))
if meta.get("uuid") != uuid:
    sys.exit(f"{path}: uuid is {meta.get('uuid')!r}, expected {uuid!r}")
if shell not in meta.get("shell-version", []):
    sys.exit(f"{uuid} version {meta.get('version')} supports GNOME Shell "
             f"{meta.get('shell-version')}, not {shell}.")
print(f"{uuid}: version {meta.get('version')}, GNOME Shell {shell} supported")
PY
done
# Files asks Sushi over D-Bus for the preview.
test -f /usr/share/dbus-1/services/org.gnome.NautilusPreviewer.service

# --- Layouts -----------------------------------------------------------------

layouts=/usr/share/goldfish/layouts
install -d -m 0755 "$layouts"

# Writes both files to /usr/share/goldfish/layouts/, each with the
# extensions that the optional parts added to the default list
# (config/dconf/local.d/ and the files those parts write there) appended to
# its own list. Checks them against the installed schemas, that they set the
# same keys (apart from the settings of Dash to Dock and Blur my Shell,
# which only the dock uses), so that either one replaces the other completely, and that
# "taskbar" is what every account gets by default (local.d/, or the key's own
# default where local.d does not set it).
python3 - /ctx/config/dconf/layouts "$layouts" /etc/dconf/db/local.d <<'PY'
import os
import sys
from gi.repository import Gio, GLib

source_dir, layouts, local = sys.argv[1:]
schemas = Gio.SettingsSchemaSource.get_default()
by_path = {}
for schema_id in schemas.list_schemas(True)[0]:
    schema = schemas.lookup(schema_id, True)
    if schema.get_path():
        by_path[schema.get_path()] = schema

def load(file):
    keyfile = GLib.KeyFile()
    keyfile.load_from_file(file, GLib.KeyFileFlags.KEEP_COMMENTS)
    return keyfile

def values(keyfile):
    return {("/" + group.strip("/") + "/", key): keyfile.get_value(group, key)
            for group in keyfile.get_groups()[0] for key in keyfile.get_keys(group)[0]}

errors = []
defaults = {}
for name in sorted(os.listdir(local)):
    if os.path.isfile(os.path.join(local, name)):
        defaults.update(values(load(os.path.join(local, name))))
extensions_key = ("/org/gnome/shell/", "enabled-extensions")
as_type = GLib.VariantType("as")
default_extensions = GLib.Variant.parse(as_type, defaults[extensions_key], None, None).unpack()

files = {name: load(os.path.join(source_dir, name)) for name in ("taskbar", "dock")}
taskbar_own = GLib.Variant.parse(as_type, files["taskbar"].get_value("org/gnome/shell", "enabled-extensions"),
                                 None, None).unpack()
extra = [uuid for uuid in default_extensions if uuid not in taskbar_own]
print("Extensions of the optional parts, in both layouts:", extra)
parsed = {}
for name, keyfile in files.items():
    own = GLib.Variant.parse(as_type, keyfile.get_value("org/gnome/shell", "enabled-extensions"), None, None).unpack()
    keyfile.set_value("org/gnome/shell", "enabled-extensions",
                      GLib.Variant("as", own + [uuid for uuid in extra if uuid not in own]).print_(False))
    keyfile.save_to_file(os.path.join(layouts, name))
    os.chmod(os.path.join(layouts, name), 0o644)
    parsed[name] = {}
    for (path, key), text in values(keyfile).items():
        where = f"config/dconf/layouts/{name} [{path.strip('/')}] {key}"
        schema = by_path.get(path)
        if schema is None or not schema.has_key(key):
            errors.append(f"{where}: no such key in the installed schemas")
            continue
        settings_key = schema.get_key(key)
        try:
            value = GLib.Variant.parse(settings_key.get_value_type(), text, None, None)
        except GLib.Error as error:
            errors.append(f"{where}: {text!r} is not valid: {error.message}")
            continue
        if not settings_key.range_check(value):
            errors.append(f"{where}: {text!r} is not an allowed value")
            continue
        parsed[name][(path, key)] = (value, settings_key)

dock_only = ("/org/gnome/shell/extensions/dash-to-dock/", "/org/gnome/shell/extensions/blur-my-shell/")
for path, key in sorted(set(parsed["taskbar"]) ^ {k for k in parsed["dock"] if not k[0].startswith(dock_only)}):
    errors.append(f"[{path.strip('/')}] {key} is in only one of config/dconf/layouts/taskbar and dock")

for (path, key), (value, settings_key) in parsed["taskbar"].items():
    if (path, key) in defaults:
        default = GLib.Variant.parse(settings_key.get_value_type(), defaults[(path, key)], None, None)
        origin = "config/dconf/local.d/"
    else:
        default = settings_key.get_default_value()
        origin = "the key's default"
    if not value.equal(default):
        errors.append(f"config/dconf/layouts/taskbar [{path.strip('/')}] {key}: {value.print_(False)} differs "
                      f"from {origin} ({default.print_(False)})")

if errors:
    sys.exit("Errors in the layouts (config/dconf/layouts/):\n  " + "\n  ".join(errors))
for name in parsed:
    print(f"Layout {name}:", files[name].get_value("org/gnome/shell", "enabled-extensions"))
print("Layouts taskbar and dock checked.")
PY

# The database goldfish-layout that schule's profile names, with the default
# layout, until goldfish-apply-setup --boot writes the device's at the first
# start.
keyfiles=$(mktemp -d)
cp "$layouts/taskbar" "$keyfiles/50-goldfish-layout"
dconf compile /etc/dconf/db/goldfish-layout "$keyfiles"
chmod 0644 /etc/dconf/db/goldfish-layout
rm -rf "$keyfiles"

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
