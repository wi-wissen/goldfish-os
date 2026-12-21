#!/usr/bin/python3
"""The network places Files lists in its sidebar (VM test of "My files",
netdrives-test.sh). Runs as schule in the VM.

Applies the rules of Nautilus 51 (src/nautilus-sidebar.c, update_places)
to what GIO's volume monitor of this process reports: a volume without a
drive is listed by its name (mounted: by its mount's name); a mount is
left out if a volume monitor shadows it (g_mount_is_shadowed) or if it
belongs to a volume; the other mounts that are not local are listed by
their name. The file dialog of the portal is Nautilus too, and gvfs's
computer:/// (the "Network" view) follows the same rules.

    netdrives-places.py
        One JSON object: "places" [{"name", "uri", "kind"}] (kind "volume"
        for a name of a volume monitor, "mount" for a mount as gvfs names
        it), and "hidden" [{"name", "uri"}], the mounts that are shadowed.
"""

import json

from gi.repository import Gio, GLib

monitor = Gio.VolumeMonitor.get()
context = GLib.MainContext.default()
while context.pending():
    context.iteration(False)

places, hidden = [], []
for volume in monitor.get_volumes():
    if volume.get_drive() is not None:
        continue
    mount = volume.get_mount()
    root = volume.get_activation_root()
    places.append({"name": mount.get_name() if mount else volume.get_name(),
                   "uri": root.get_uri() if root else "", "kind": "volume",
                   "mounted": mount is not None})
for mount in monitor.get_mounts():
    root = mount.get_default_location()
    if mount.is_shadowed():
        hidden.append({"name": mount.get_name(), "uri": root.get_uri()})
        continue
    if mount.get_volume() is not None or root.is_native():
        continue
    places.append({"name": mount.get_name(), "uri": root.get_uri(), "kind": "mount", "mounted": True})
print(json.dumps({"places": places, "hidden": hidden}, ensure_ascii=False))
