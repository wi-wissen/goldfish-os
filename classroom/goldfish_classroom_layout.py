"""The seating plan of the app Klassenraum (classroom/): where each device's
tile stands in the room overview, per room.

A plan is {"cols": n, "cells": {device name: [column, row]}}: a grid of n
columns; cells without a device are gaps (aisles). Without a plan the
overview is sorted by seat number. A device without a cell (it joined
later, or its column was taken away) goes to the first free cells after the
last placed device.

The plans are kept by the app's root helper (goldfish-classroom-link) in
/var/lib/goldfish-classroom/layouts.json (root only), so that they survive
restarts: the home of the shared account is reset at every boot, and the
app itself writes nothing outside it.
"""

import json
import os
import re

LAYOUT_FILE = "/var/lib/goldfish-classroom/layouts.json"
NAME = re.compile(r"^[a-z0-9]+-[a-z0-9]+$")
ROOM = re.compile(r"^[a-z0-9._-]{1,32}$")
MAX_COLS = 16
MAX_ROWS = 32
MAX_CELLS = 256
MAX_ROOMS = 64
DEFAULT_COLS = 6


def clean(layout):
    """LAYOUT as a valid plan, or None. Drops what does not fit."""
    if not isinstance(layout, dict):
        return None
    cols = layout.get("cols")
    cells = layout.get("cells")
    if not isinstance(cols, int) or isinstance(cols, bool) or not 1 <= cols <= MAX_COLS or not isinstance(cells, dict):
        return None
    out, taken = {}, set()
    for name, cell in list(cells.items())[:MAX_CELLS]:
        if not isinstance(name, str) or not NAME.match(name) or not isinstance(cell, (list, tuple)) or len(cell) != 2:
            continue
        col, row = cell
        if not all(isinstance(v, int) and not isinstance(v, bool) for v in (col, row)):
            continue
        if not (0 <= col < cols and 0 <= row < MAX_ROWS) or (col, row) in taken:
            continue
        taken.add((col, row))
        out[name] = [col, row]
    return {"cols": cols, "cells": out}


def positions(layout, names):
    """{name: index} for the devices NAMES (in seat order) in LAYOUT; index =
    row * cols + column. Devices without a cell get the free cells after the
    last placed one."""
    cols = layout["cols"]
    result = {}
    for name in names:
        cell = layout["cells"].get(name)
        if cell is not None:
            result[name] = cell[1] * cols + cell[0]
    index = max(result.values(), default=-1) + 1
    for name in names:
        if name not in result:
            result[name] = index
            index += 1
    return result


def from_positions(places, cols):
    """A plan from {name: index}."""
    return {"cols": cols, "cells": {name: [i % cols, i // cols] for name, i in places.items()}}


def default(names, cols=DEFAULT_COLS):
    """The order by seat as a plan (the start of arranging)."""
    return from_positions({name: i for i, name in enumerate(names)}, cols)


class Store:
    """The plans of all rooms in LAYOUT_FILE (root, 0600)."""

    def __init__(self, path=LAYOUT_FILE):
        self.path = path
        self.rooms = {}
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {}
        rooms = data.get("rooms", {}) if isinstance(data, dict) else {}
        for room, layout in list(rooms.items() if isinstance(rooms, dict) else [])[:MAX_ROOMS]:
            layout = clean(layout)
            if isinstance(room, str) and ROOM.match(room) and layout:
                self.rooms[room] = layout

    def set(self, room, layout):
        """Keeps LAYOUT for ROOM (None removes it); False if not valid."""
        if not isinstance(room, str) or not ROOM.match(room):
            return False
        if layout is None:
            self.rooms.pop(room, None)
        else:
            layout = clean(layout)
            if layout is None or (room not in self.rooms and len(self.rooms) >= MAX_ROOMS):
                return False
            self.rooms[room] = layout
        self.save()
        return True

    def save(self):
        os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
        tmp = self.path + ".new"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "rooms": self.rooms}, f, indent=1, sort_keys=True)
        os.replace(tmp, self.path)
