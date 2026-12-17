#!/usr/bin/python3
# Classroom spike (throwaway, never merged): the root side of the lock.
# Owns org.goldfish.SpikeClassroom on the system bus (only root may, see
# org.goldfish.SpikeClassroom.conf) and holds the property Locked. Only root
# may call SetLocked; everyone may read Locked and see it change. The shell
# extension follows Locked. In the real design the teacher's command would
# arrive here over the network (authenticated by this service), never on the
# pupil's session bus.
from gi.repository import Gio, GLib

XML = """<node><interface name="org.goldfish.SpikeClassroom">
  <method name="SetLocked"><arg type="b" name="locked" direction="in"/></method>
  <property name="Locked" type="b" access="read"/>
</interface></node>"""
NAME = "org.goldfish.SpikeClassroom"
PATH = "/org/goldfish/SpikeClassroom"
state = {"locked": False}
info = Gio.DBusNodeInfo.new_for_xml(XML).interfaces[0]


def method(conn, sender, path, iface, name, params, inv):
    if name == "SetLocked":
        state["locked"] = params.unpack()[0]
        print(f"SetLocked({state['locked']}) from {sender}", flush=True)
        conn.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                         GLib.Variant("(sa{sv}as)", (NAME, {"Locked": GLib.Variant("b", state["locked"])}, [])))
        inv.return_value(None)


def get_prop(conn, sender, path, iface, prop):
    return GLib.Variant("b", state["locked"])


def on_bus(conn, name):
    conn.register_object(PATH, info, method, get_prop, None)


Gio.bus_own_name(Gio.BusType.SYSTEM, NAME, Gio.BusNameOwnerFlags.NONE, on_bus,
                 lambda c, n: print("name acquired", flush=True),
                 lambda c, n: print("name lost", flush=True))
GLib.MainLoop().run()
