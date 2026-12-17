#!/usr/bin/python3
# Classroom spike (throwaway, never merged): screen capture and input
# injection through Mutter's own D-Bus APIs, without the desktop portal.
#
#   agent.py capture --mode thumb|stream --out DIR [--duration S] [--rd]
#                    [--recording] [--reconnect] [--max-rate N/D]
#   agent.py inject  --out DIR ACTION...
#
# capture: org.gnome.Mutter.ScreenCast CreateSession + RecordMonitor (primary
#   monitor, cursor embedded), PipeWire node -> GStreamer pipewiresrc ->
#   PNG/JPEG files. --rd links the screen cast to an
#   org.gnome.Mutter.RemoteDesktop session (as gnome-remote-desktop does).
#   --recording sets the stream property is-recording (GNOME Shell then
#   shows its "recording" indicator instead of "screen sharing").
#   --virtual: record a new virtual monitor (RecordVirtual) instead of the
#   primary one; for GNOME this is a second monitor plugged in.
#   --reconnect: when the session is closed (for example the pupil clicked
#   the stop button in the panel) start a new one after 3 s.
# inject: RemoteDesktop session + linked screen cast (needed for absolute
#   pointer coordinates), then ACTIONs: move:X,Y click:BUTTON key:KEYSYM
#   type:TEXT sleep:S.
#
# Every event is printed as one JSON line on stdout.
import argparse
import json
import os
import sys
import time

import gi

gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

Gst.init(None)

SC = "org.gnome.Mutter.ScreenCast"
RD = "org.gnome.Mutter.RemoteDesktop"


def log(event, **kw):
    kw["event"] = event
    kw["t"] = round(time.time(), 3)
    print(json.dumps(kw), flush=True)


class Agent:
    def __init__(self, args):
        self.args = args
        self.loop = GLib.MainLoop()
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.pipeline = None
        self.frames = 0
        self.saved = 0
        self.first_frame_t = None
        self.subs = []
        self.sc_path = self.rd_path = self.stream_path = None
        self.sessions = 0
        os.makedirs(args.out, exist_ok=True)

    def call(self, dest, path, iface, method, params=None, rtype=None):
        return self.bus.call_sync(
            dest, path, iface, method, params,
            GLib.VariantType(rtype) if rtype else None,
            Gio.DBusCallFlags.NONE, 10000, None)

    # --- sessions -------------------------------------------------------
    def start_session(self):
        self.sessions += 1
        a = self.args
        props = {}
        if a.rd:
            self.rd_path = self.call(RD, "/org/gnome/Mutter/RemoteDesktop", RD,
                                     "CreateSession", None, "(o)")[0]
            rd_id = self.call(RD, self.rd_path, "org.freedesktop.DBus.Properties", "Get",
                              GLib.Variant("(ss)", (RD + ".Session", "SessionId")),
                              "(v)")[0]
            props["remote-desktop-session-id"] = GLib.Variant("s", rd_id)
            self.subscribe(RD, RD + ".Session", "Closed", self.rd_path, self.on_closed)
        self.sc_path = self.call(SC, "/org/gnome/Mutter/ScreenCast", SC, "CreateSession",
                                 GLib.Variant("(a{sv})", (props,)), "(o)")[0]
        self.subscribe(SC, SC + ".Session", "Closed", self.sc_path, self.on_closed)
        stream_props = {"cursor-mode": GLib.Variant("u", 1)}
        if a.recording:
            stream_props["is-recording"] = GLib.Variant("b", True)
        if a.virtual:
            # A virtual monitor: GNOME treats it like a monitor that was just
            # plugged in (is-platform), 1280x800.
            stream_props["is-platform"] = GLib.Variant("b", True)
            stream_props["modes"] = GLib.Variant("aa{sv}", [{
                "size": GLib.Variant("(uu)", (1280, 800)),
                "refresh-rate": GLib.Variant("d", 60.0),
                "is-preferred": GLib.Variant("b", True)}])
            self.stream_path = self.call(SC, self.sc_path, SC + ".Session", "RecordVirtual",
                                         GLib.Variant("(a{sv})", (stream_props,)), "(o)")[0]
        else:
            self.stream_path = self.call(SC, self.sc_path, SC + ".Session", "RecordMonitor",
                                         GLib.Variant("(sa{sv})", ("", stream_props)), "(o)")[0]
        self.subscribe(SC, SC + ".Stream", "PipeWireStreamAdded", self.stream_path,
                       self.on_stream_added)
        if a.rd:
            self.call(RD, self.rd_path, RD + ".Session", "Start")
        else:
            self.call(SC, self.sc_path, SC + ".Session", "Start")
        log("session-started", n=self.sessions, screencast=self.sc_path,
            remote_desktop=self.rd_path, stream=self.stream_path,
            recording=bool(a.recording))

    def subscribe(self, sender, iface, member, path, cb):
        self.subs.append(self.bus.signal_subscribe(
            sender, iface, member, path, None, Gio.DBusSignalFlags.NONE,
            lambda c, s, p, i, m, params: cb(m, p, params.unpack())))

    def stop_session(self):
        for sid in self.subs:
            self.bus.signal_unsubscribe(sid)
        self.subs = []
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        try:
            if self.rd_path:
                self.call(RD, self.rd_path, RD + ".Session", "Stop")
            elif self.sc_path:
                self.call(SC, self.sc_path, SC + ".Session", "Stop")
        except GLib.Error as e:
            log("stop-error", error=e.message)
        self.sc_path = self.rd_path = self.stream_path = None

    def on_closed(self, member, path, params):
        log("session-closed", path=path, by="mutter/shell (e.g. stop button in the panel)")
        if self.pipeline:
            self.pipeline.set_state(Gst.State.NULL)
            self.pipeline = None
        for sid in self.subs:
            self.bus.signal_unsubscribe(sid)
        self.subs = []
        self.sc_path = self.rd_path = self.stream_path = None
        if self.args.reconnect:
            GLib.timeout_add_seconds(3, self.reconnect)

    def reconnect(self):
        try:
            self.start_session()
        except GLib.Error as e:
            log("reconnect-failed", error=e.message)
            GLib.timeout_add_seconds(3, self.reconnect)
        return False

    # --- frames ---------------------------------------------------------
    def on_stream_added(self, member, path, params):
        node = params[0]
        log("pipewire-node", node=node)
        a = self.args
        rate = ""
        if a.max_rate:
            rate = f",max-framerate={a.max_rate}"
        if a.mode == "thumb":
            # One small picture every 2 s; keepalive repeats the last frame
            # if the screen does not change.
            tail = ("videoconvert ! videoscale ! video/x-raw,width=480,height=270 ! "
                    "videorate drop-only=true ! video/x-raw,framerate=1/2 ! pngenc ! "
                    "appsink name=sink emit-signals=true sync=false")
        else:
            tail = ("videoconvert ! videoscale ! video/x-raw,width=1280,height=720 ! "
                    "jpegenc quality=70 ! appsink name=sink emit-signals=true sync=false")
        # Second branch: a full-size PNG every 10 s (the first three are kept).
        desc = (f"pipewiresrc path={node} do-timestamp=true keepalive-time=1000 "
                f"! video/x-raw{rate} ! tee name=t "
                f"t. ! queue leaky=downstream max-size-buffers=2 ! {tail} "
                f"t. ! queue leaky=downstream max-size-buffers=1 ! videorate drop-only=true ! "
                f"video/x-raw,framerate=1/10 ! videoconvert ! pngenc ! "
                f"appsink name=full emit-signals=true sync=false")
        log("pipeline", desc=desc)
        self.pipeline = Gst.parse_launch(desc)
        sink = self.pipeline.get_by_name("sink")
        sink.connect("new-sample", self.on_sample)
        self.pipeline.get_by_name("full").connect("new-sample", self.on_full)
        pbus = self.pipeline.get_bus()
        pbus.add_signal_watch()
        pbus.connect("message::error", lambda b, m: log("gst-error", error=str(m.parse_error())))
        pbus.connect("message::eos", lambda b, m: log("gst-eos"))
        self.pipeline.set_state(Gst.State.PLAYING)

    def on_sample(self, sink):
        sample = sink.emit("pull-sample")
        buf = sample.get_buffer()
        self.frames += 1
        now = time.time()
        if self.first_frame_t is None:
            self.first_frame_t = now
            caps = sample.get_caps().to_string()
            log("first-frame", caps=caps)
        ext = "png" if self.args.mode == "thumb" else "jpg"
        keep = self.args.mode == "thumb" or self.frames % 25 == 1
        if keep:
            ok, info = buf.map(Gst.MapFlags.READ)
            if ok:
                name = f"{self.args.out}/{self.args.mode}-s{self.sessions}-{self.frames:05d}.{ext}"
                with open(name, "wb") as f:
                    f.write(info.data)
                buf.unmap(info)
                self.saved += 1
        if self.frames % 10 == 0 or self.args.mode == "thumb":
            log("frame", n=self.frames, session=self.sessions,
                rate=round(self.frames / max(now - self.first_frame_t, 0.001), 2))
        return Gst.FlowReturn.OK

    def on_full(self, sink):
        sample = sink.emit("pull-sample")
        self.full = getattr(self, "full", 0) + 1
        if self.full <= 3:
            s = sample.get_caps().get_structure(0)
            buf = sample.get_buffer()
            ok, info = buf.map(Gst.MapFlags.READ)
            if ok:
                with open(f"{self.args.out}/full-s{self.sessions}-{self.full}.png", "wb") as f:
                    f.write(info.data)
                buf.unmap(info)
            log("full-frame", n=self.full, width=s.get_value("width"), height=s.get_value("height"))
        return Gst.FlowReturn.OK

    def run_capture(self):
        self.start_session()
        if self.args.duration:
            GLib.timeout_add_seconds(self.args.duration, self.finish)
        self.loop.run()

    def finish(self):
        log("finish", frames=self.frames, saved=self.saved, sessions=self.sessions)
        self.stop_session()
        self.loop.quit()
        return False

    # --- input ----------------------------------------------------------
    def run_inject(self):
        self.args.rd = True
        self.args.mode = "thumb"
        self.start_session()
        ctx = self.loop.get_context()
        deadline = time.time() + 10
        while self.pipeline is None and time.time() < deadline:
            ctx.iteration(False)
            time.sleep(0.05)
        for _ in range(20):
            ctx.iteration(False)
            time.sleep(0.05)
        s = RD + ".Session"
        for action in self.args.actions:
            kind, _, val = action.partition(":")
            try:
                if kind == "move":
                    x, y = (float(v) for v in val.split(","))
                    self.call(RD, self.rd_path, s, "NotifyPointerMotionAbsolute",
                              GLib.Variant("(sdd)", (self.stream_path, x, y)))
                elif kind == "click":
                    btn = {"1": 0x110, "2": 0x112, "3": 0x111}[val or "1"]  # BTN_LEFT etc.
                    self.call(RD, self.rd_path, s, "NotifyPointerButton", GLib.Variant("(ib)", (btn, True)))
                    self.call(RD, self.rd_path, s, "NotifyPointerButton", GLib.Variant("(ib)", (btn, False)))
                elif kind == "key":
                    sym = int(val, 0)
                    self.call(RD, self.rd_path, s, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, True)))
                    self.call(RD, self.rd_path, s, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, False)))
                elif kind == "type":
                    for ch in val:
                        sym = 0xff0d if ch == "\n" else ord(ch)
                        self.call(RD, self.rd_path, s, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, True)))
                        self.call(RD, self.rd_path, s, "NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, False)))
                        time.sleep(0.03)
                elif kind == "sleep":
                    t_end = time.time() + float(val)
                    while time.time() < t_end:
                        ctx.iteration(False)
                        time.sleep(0.05)
                log("injected", action=action)
            except GLib.Error as e:
                log("inject-error", action=action, error=e.message)
            for _ in range(5):
                ctx.iteration(False)
                time.sleep(0.05)
        self.finish()


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("--mode", choices=["thumb", "stream"], default="thumb")
    c.add_argument("--out", required=True)
    c.add_argument("--duration", type=int, default=0)
    c.add_argument("--rd", action="store_true")
    c.add_argument("--recording", action="store_true")
    c.add_argument("--reconnect", action="store_true")
    c.add_argument("--max-rate", default="")
    c.add_argument("--virtual", action="store_true")
    i = sub.add_parser("inject")
    i.add_argument("--out", required=True)
    i.add_argument("actions", nargs="+")
    args = p.parse_args()
    args.recording = getattr(args, "recording", False)
    args.reconnect = getattr(args, "reconnect", False)
    args.max_rate = getattr(args, "max_rate", "")
    args.virtual = getattr(args, "virtual", False)
    log("start", cmd=args.cmd, uid=os.getuid(), bus=os.environ.get("DBUS_SESSION_BUS_ADDRESS"))
    try:
        a = Agent(args)
        if args.cmd == "capture":
            a.run_capture()
        else:
            a.run_inject()
    except GLib.Error as e:
        log("fatal", error=e.message)
        sys.exit(2)


if __name__ == "__main__":
    main()
