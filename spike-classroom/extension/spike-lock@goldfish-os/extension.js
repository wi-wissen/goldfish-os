// Classroom spike (throwaway, never merged): a GNOME Shell extension that
// covers every monitor with "Bildschirm ist gesperrt" and takes all input
// (Main.pushModal with Shell.ActionMode.NONE), and gives it back on request.
//
// Two ways to command it:
//   - session bus, org.goldfish.SpikeLock: Lock(s) / Unlock() / Probe().
//     Any process of the user may call these (that is what the spike shows).
//   - system bus, org.goldfish.SpikeClassroom (a root service, lockd.py):
//     property Locked. Only root may own that name and set it (D-Bus policy).
//     While the root service says Locked, Unlock() on the session bus is
//     refused.
// Probe() returns JSON for the test: lock state, grab, action mode,
// monitors, pointer, and where GNOME Shell's sharing/recording indicators
// are on screen.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const IFACE = `<node>
  <interface name="org.goldfish.SpikeLock">
    <method name="Lock"><arg type="s" name="message" direction="in"/></method>
    <method name="Unlock"><arg type="b" name="done" direction="out"/></method>
    <method name="Probe"><arg type="s" name="json" direction="out"/></method>
    <property name="Locked" type="b" access="read"/>
  </interface>
</node>`;

const SYS_NAME = 'org.goldfish.SpikeClassroom';
const SYS_PATH = '/org/goldfish/SpikeClassroom';

export default class SpikeLockExtension extends Extension {
    enable() {
        this._locked = false;
        this._systemLocked = false;
        this._message = 'Bildschirm ist gesperrt';
        this._group = null;
        this._grab = null;
        this._log = [];

        this._dbus = Gio.DBusExportedObject.wrapJSObject(IFACE, this);
        this._dbus.export(Gio.DBus.session, '/org/goldfish/SpikeLock');
        this._nameId = Gio.bus_own_name_on_connection(Gio.DBus.session,
            'org.goldfish.SpikeLock', Gio.BusNameOwnerFlags.NONE, null, null);

        this._monitorsId = Main.layoutManager.connect('monitors-changed',
            () => this._rebuild('monitors-changed'));
        this._childId = Main.uiGroup.connect('child-added', () => {
            if (this._group)
                Main.uiGroup.set_child_above_sibling(this._group, null);
        });

        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM,
            Gio.DBusProxyFlags.DO_NOT_AUTO_START, null,
            SYS_NAME, SYS_PATH, SYS_NAME, null, (o, res) => {
                try {
                    this._sys = Gio.DBusProxy.new_for_bus_finish(res);
                } catch (e) {
                    this._note(`system proxy: ${e.message}`);
                    return;
                }
                this._sys.connect('g-properties-changed', () => this._syncSystem());
                this._sys.connect('notify::g-name-owner', () => this._syncSystem());
                this._syncSystem();
            });
    }

    disable() {
        this._unlockNow();
        Main.layoutManager.disconnect(this._monitorsId);
        Main.uiGroup.disconnect(this._childId);
        Gio.bus_unown_name(this._nameId);
        this._dbus.unexport();
        this._dbus = null;
        this._sys = null;
    }

    _note(text) {
        this._log.push(`${GLib.DateTime.new_now_local().format('%T')} ${text}`);
        if (this._log.length > 40)
            this._log.shift();
    }

    _syncSystem() {
        const v = this._sys?.get_name_owner()
            ? this._sys.get_cached_property('Locked') : null;
        const locked = v ? v.unpack() : false;
        this._note(`system service says Locked=${locked}`);
        this._systemLocked = locked;
        if (locked)
            this._lockNow('Bildschirm ist gesperrt');
        else
            this._unlockNow();
    }

    // --- D-Bus methods (session bus) ---------------------------------------
    Lock(message) {
        this._note('Lock() over the session bus');
        this._lockNow(message || 'Bildschirm ist gesperrt');
    }

    Unlock() {
        if (this._systemLocked) {
            this._note('Unlock() over the session bus refused: locked by the system service');
            return false;
        }
        this._note('Unlock() over the session bus');
        this._unlockNow();
        return true;
    }

    get Locked() {
        return this._locked;
    }

    Probe() {
        const [px, py] = global.get_pointer();
        const indicators = [];
        const walk = actor => {
            if (actor instanceof St.Widget) {
                for (const cls of ['screen-sharing-indicator', 'screen-recording-indicator', 'privacy-indicator']) {
                    if (actor.has_style_class_name(cls)) {
                        const [x, y] = actor.get_transformed_position();
                        const [w, h] = actor.get_transformed_size();
                        indicators.push({cls, visible: actor.visible, mapped: actor.mapped,
                            x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h)});
                    }
                }
            }
            for (const c of actor.get_children())
                walk(c);
        };
        walk(global.stage);
        const grabActor = global.stage.get_grab_actor?.();
        return JSON.stringify({
            locked: this._locked,
            systemLocked: this._systemLocked,
            actionMode: Main.actionMode,
            modalCount: Main.modalCount,
            ourGrabOnTop: !!this._group && grabActor === this._group,
            grabActor: grabActor ? `${grabActor.constructor.name}:${grabActor.name ?? ''}` : null,
            keyFocus: global.stage.get_key_focus()?.toString() ?? null,
            monitors: Main.layoutManager.monitors.map(m => [m.x, m.y, m.width, m.height]),
            covers: this._group ? this._group.get_n_children() : 0,
            pointer: [px, py],
            focusWindow: global.display.focus_window?.get_title() ?? null,
            oskVisible: Main.layoutManager.keyboardBox.visible && Main.layoutManager.keyboardBox.mapped,
            overviewVisible: Main.overview.visible,
            indicators,
            log: this._log,
        });
    }

    // --- the cover ---------------------------------------------------------
    _build() {
        const group = new St.Widget({
            name: 'goldfishSpikeLock',
            reactive: true,
            can_focus: true,
            x: 0, y: 0,
            width: global.stage.width,
            height: global.stage.height,
        });
        for (const m of Main.layoutManager.monitors) {
            const cover = new St.Widget({
                style: 'background-color: #1B2B4B;',
                reactive: true,
                x: m.x, y: m.y, width: m.width, height: m.height,
                layout_manager: new Clutter.BinLayout(),
            });
            cover.add_child(new St.Label({
                text: this._message,
                style: 'color: #F2F4F8; font-size: 48px; font-weight: bold;',
                x_align: Clutter.ActorAlign.CENTER,
                y_align: Clutter.ActorAlign.CENTER,
            }));
            group.add_child(cover);
        }
        // Swallow everything that reaches the cover.
        for (const sig of ['button-press-event', 'button-release-event', 'key-press-event',
            'key-release-event', 'scroll-event', 'touch-event', 'motion-event'])
            group.connect(sig, () => Clutter.EVENT_STOP);
        return group;
    }

    _lockNow(message) {
        this._message = message;
        if (this._locked) {
            this._rebuild('lock again');
            return;
        }
        this._group = this._build();
        Main.layoutManager.addTopChrome(this._group);
        Main.uiGroup.set_child_above_sibling(this._group, null);
        this._grab = Main.pushModal(this._group, {actionMode: Shell.ActionMode.NONE});
        this._locked = true;
        this._note(`locked; grab seat state ${this._grab.get_seat_state()}`);
        Main.messageTray.bannerBlocked = true;
    }

    _unlockNow() {
        if (!this._locked)
            return;
        if (this._grab)
            Main.popModal(this._grab);
        this._grab = null;
        Main.layoutManager.removeChrome(this._group);
        this._group.destroy();
        this._group = null;
        this._locked = false;
        Main.messageTray.bannerBlocked = false;
        this._note('unlocked');
    }

    _rebuild(why) {
        if (!this._locked)
            return;
        this._note(`rebuild (${why}), ${Main.layoutManager.monitors.length} monitors`);
        // Keep the grab while the covers are replaced.
        const old = this._group;
        const fresh = this._build();
        Main.layoutManager.addTopChrome(fresh);
        Main.uiGroup.set_child_above_sibling(fresh, null);
        const grab = Main.pushModal(fresh, {actionMode: Shell.ActionMode.NONE});
        if (this._grab)
            Main.popModal(this._grab);
        Main.layoutManager.removeChrome(old);
        old.destroy();
        this._group = fresh;
        this._grab = grab;
    }
}
