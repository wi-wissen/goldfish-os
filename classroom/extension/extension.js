// Goldfish OS, classroom management: what the pupil side shows on screen.
//
// A view only. The state belongs to the root service goldfish-classroomd
// (io.github.wi_wissen.GoldfishOS.Classroom on the system bus; only root may
// own that name, and it has no methods). This extension follows its two
// properties:
//
//   Locked  a cover over every monitor, "Bildschirm ist gesperrt", that takes
//           all input (Main.pushModal with Shell.ActionMode.NONE: no
//           keyboard shortcut, no overview, no notification gets through).
//           Open windows stay as they are underneath.
//   Connected  one indicator in the panel while a controlling device is
//           connected. A click on it opens the signs ("Melden") and tells
//           about the blocks (internet, network drives): controls.js. While
//           no pictures are taken (the teacher's window is minimised), it
//           shows only the raised hand of "Melden" (or the raised sign).
//   Viewed  pictures of the screen are taken: the indicator says
//           "Fernansicht aktiv".
//   Controlled  the same indicator (same menu) says "Fernsteuerung aktiv", in
//           orange, while a controlling device has keyboard and mouse
//           (large view in mode control).
//   Shown   "fullscreen": the teacher's screen is shown ("Bildschirm
//           zeigen"): the same cover, black, with the picture of the viewer's
//           window on it (a clone of the window of the process ShownPid,
//           goldfish-classroom-viewer), so nothing else is seen and no
//           input gets anywhere; it comes before the lock's cover, which is
//           back when the showing ends while Locked. "window": the viewer
//           is a normal window, brought to the front when it opens.
//
// While the service does not run (no classroom.json, a teacher PC), the
// extension shows nothing. After GNOME Shell re-enables extensions it reads
// the state again.
//
// GNOME's own indicator: the pictures are taken with Mutter's screen cast
// marked as a recording (goldfish-classroom-capture), for which GNOME Shell
// shows a small red dot (RemoteAccessApplet in js/ui/status/remoteAccess.js
// of gnome-shell 51) instead of the "screen sharing" button. While this
// extension shows "Fernansicht aktiv", it hides that dot, so that there is
// one indicator, not two; if anything else records at the same time, the
// dot stays. The dot's _sync() is wrapped with the InjectionManager of the
// extension API, and restored on disable.
//
// Control goes through Mutter's remote desktop interface, for which GNOME
// Shell shows its "screen sharing" button with a stop button
// (ScreenSharingIndicator in the same file). While Controlled is true and
// that session is the only one, it is hidden the same way: the pupil sees
// "Fernsteuerung aktiv" instead.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension, InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import {RemoteAccessApplet, ScreenSharingIndicator} from 'resource:///org/gnome/shell/ui/status/remoteAccess.js';

import {Controls} from './controls.js';
import {TeacherShow} from './teacher.js';

const BUS_NAME = 'io.github.wi_wissen.GoldfishOS.Classroom';
const OBJECT_PATH = '/io/github/wi_wissen/GoldfishOS/Classroom';
const INTERFACE = 'io.github.wi_wissen.GoldfishOS.Classroom1';

// German if the session's language is German, otherwise English.
const GERMAN = GLib.get_language_names().some(name => name.startsWith('de'));
const TEXT = GERMAN
    ? {locked: 'Bildschirm ist gesperrt', viewed: 'Fernansicht aktiv', controlled: 'Fernsteuerung aktiv',
        shown: 'Bildschirm wird gezeigt'}
    : {locked: 'Screen is locked', viewed: 'Remote view active', controlled: 'Remote control active',
        shown: 'The screen is shown'};

// Read by the wrapped _sync() of GNOME's recording dot and sharing button.
let viewed = false;
let controlled = false;

const Indicator = GObject.registerClass(
class GoldfishClassroomIndicator extends PanelMenu.Button {
    _init() {
        // Its menu: the signs (controls.js).
        super._init(0.5, 'Goldfish classroom', false);
        const box = new St.BoxLayout({style_class: 'goldfish-classroom-indicator-box'});
        this._icon = new St.Icon({
            icon_name: 'screen-shared-symbolic',
            style_class: 'system-status-icon goldfish-classroom-indicator-icon',
        });
        box.add_child(this._icon);
        this._label = new St.Label({text: TEXT.viewed, y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._label);
        this._box = box;
        this.add_child(box);
    }

    // VIEWED: pictures are taken; CONTROLLED: keyboard and mouse too; SIGN:
    // the raised sign, shown while no pictures are taken.
    setState(viewed, controlled, sign) {
        this._label.visible = viewed;
        this._label.text = controlled ? TEXT.controlled : TEXT.viewed;
        if (controlled)
            this._icon.icon_name = 'input-mouse-symbolic';
        else if (viewed)
            this._icon.icon_name = 'screen-shared-symbolic';
        else
            this._icon.icon_name = `io.github.wi_wissen.GoldfishOS.Classroom-sign-${sign || 'question'}-symbolic`;
        // The orange pill is the panel button itself, so that it has the
        // height, margin and radius of the other items' hover background.
        if (controlled)
            this.add_style_class_name('goldfish-classroom-controlled');
        else
            this.remove_style_class_name('goldfish-classroom-controlled');
    }
});

export default class GoldfishClassroomExtension extends Extension {
    enable() {
        this._cover = null;     // 'locked', 'shown' or null
        this._clone = null;
        this._cloneSource = null;
        this._group = null;
        this._grab = null;
        this._indicator = null;
        this._proxy = null;
        this._cancellable = new Gio.Cancellable();
        this._controls = new Controls(this);
        this._teacher = new TeacherShow(this.uuid);

        this._injections = new InjectionManager();
        this._injections.overrideMethod(RemoteAccessApplet.prototype, '_sync', original => function () {
            original.call(this);
            if (!this._indicator || !this._handles)
                return;
            const screenshotUI = Main.screenshotUI.screencast_in_progress ? 1 : 0;
            if (viewed && this._handles.size - screenshotUI <= 1)
                this._indicator.visible = false;
        });
        this._injections.overrideMethod(ScreenSharingIndicator.prototype, '_sync', original => function () {
            original.call(this);
            if (controlled && this._handles?.size <= 1)
                this.hide();
        });

        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => this._rebuild());
        // The viewer's window opened ("Bildschirm zeigen").
        this._mapId = global.window_manager.connect('map', (_wm, actor) => this._onMap(actor));
        // Anything added to the top of the stage later goes below the cover.
        this._childId = Main.uiGroup.connect('child-added', () => {
            if (this._group)
                Main.uiGroup.set_child_above_sibling(this._group, null);
        });

        Gio.DBusProxy.new_for_bus(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.DO_NOT_AUTO_START, null,
            BUS_NAME, OBJECT_PATH, INTERFACE, this._cancellable, (_o, result) => {
                try {
                    this._proxy = Gio.DBusProxy.new_for_bus_finish(result);
                } catch (e) {
                    if (!e.matches(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                        console.warn(`goldfish-classroom: ${e.message}`);
                    return;
                }
                this._proxy.connectObject(
                    'g-properties-changed', () => this._sync(),
                    'notify::g-name-owner', () => this._sync(), this);
                this._sync();
            });
    }

    disable() {
        this._cancellable.cancel();
        this._proxy?.disconnectObject(this);
        this._proxy = null;
        Main.layoutManager.disconnect(this._monitorsId);
        Main.uiGroup.disconnect(this._childId);
        global.window_manager.disconnect(this._mapId);
        this._setCover(null);
        this._setViewed(false, false, false);
        this._controls.destroy();
        this._controls = null;
        this._teacher.destroy();
        this._teacher = null;
        this._injections.clear();
        this._injections = null;
    }

    _property(name) {
        if (!this._proxy?.get_name_owner())
            return false;
        return this._proxy.get_cached_property(name)?.unpack() ?? false;
    }

    _sync() {
        if (this._property('Shown') === 'fullscreen')
            this._setCover('shown');
        else if (this._property('Locked'))
            this._setCover('locked');
        else
            this._setCover(null);
        this._syncClone();
        this._setViewed(this._property('Connected') || this._property('Viewed'), this._property('Viewed'),
            this._property('Controlled'));
        this._controls.sync(this._proxy, this._indicator);
    }

    // --- "Fernansicht aktiv" ---------------------------------------------------

    _setViewed(connected, value, control) {
        value = connected && value;
        control = value && control;
        if (connected && !this._indicator) {
            this._indicator = new Indicator();
            // In the right part of the panel, next to the clock.
            Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
        } else if (!connected && this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }
        this._indicator?.setState(value, control, this._property('Sign') || '');
        if (viewed !== value) {
            viewed = value;
            Main.panel.statusArea.quickSettings?._remoteAccess?._sync?.();
        }
        if (controlled !== control) {
            controlled = control;
            Main.panel.statusArea.screenSharing?._sync?.();
        }
    }

    // --- The cover -----------------------------------------------------------------

    _build(kind) {
        this._dropClone();
        this._covers = [];
        const group = new St.Widget({
            name: 'goldfishClassroomLock',
            reactive: true,
            can_focus: true,
            x: 0,
            y: 0,
            width: global.stage.width,
            height: global.stage.height,
        });
        for (const monitor of Main.layoutManager.monitors) {
            const cover = new St.Widget({
                style_class: kind === 'shown' ? 'goldfish-classroom-cover goldfish-classroom-shown'
                    : 'goldfish-classroom-cover',
                reactive: true,
                x: monitor.x,
                y: monitor.y,
                width: monitor.width,
                height: monitor.height,
                layout_manager: new Clutter.BinLayout(),
            });
            const box = new St.BoxLayout({
                style_class: 'goldfish-classroom-cover-box',
                orientation: Clutter.Orientation.VERTICAL,
                x_align: Clutter.ActorAlign.CENTER,
                y_align: Clutter.ActorAlign.CENTER,
            });
            box.add_child(new St.Icon({
                icon_name: kind === 'shown' ? 'screen-shared-symbolic' : 'system-lock-screen-symbolic',
                style_class: 'goldfish-classroom-cover-icon',
                x_align: Clutter.ActorAlign.CENTER,
            }));
            box.add_child(new St.Label({
                text: kind === 'shown' ? TEXT.shown : TEXT.locked,
                style_class: 'goldfish-classroom-cover-title',
                x_align: Clutter.ActorAlign.CENTER,
            }));
            cover.add_child(box);
            group.add_child(cover);
            this._covers.push({cover, box, monitor});
        }
        // Everything that reaches the cover ends there.
        for (const signal of ['button-press-event', 'button-release-event', 'key-press-event',
            'key-release-event', 'scroll-event', 'touch-event', 'motion-event'])
            group.connect(signal, () => Clutter.EVENT_STOP);
        return group;
    }

    // The cover of KIND ('locked', 'shown') or none (null). A new cover takes
    // the input before the old one lets go of it.
    _setCover(kind) {
        if (kind === this._cover)
            return;
        const old = this._group;
        const oldGrab = this._grab;
        this._group = null;
        this._grab = null;
        if (kind) {
            this._group = this._build(kind);
            Main.layoutManager.addTopChrome(this._group);
            Main.uiGroup.set_child_above_sibling(this._group, null);
            this._grab = Main.pushModal(this._group, {actionMode: Shell.ActionMode.NONE});
        } else {
            this._dropClone();
        }
        if (oldGrab)
            Main.popModal(oldGrab);
        if (old) {
            Main.layoutManager.removeChrome(old);
            old.destroy();
        }
        Main.messageTray.bannerBlocked = kind !== null;
        this._cover = kind;
    }

    // --- "Bildschirm zeigen" ---------------------------------------------------------

    // The window of the viewer the root service started, or null.
    _viewerActor() {
        const pid = this._property('ShownPid');
        if (!pid)
            return null;
        return global.get_window_actors().find(actor => actor.meta_window?.get_pid() === pid) ?? null;
    }

    _onMap(actor) {
        if (actor !== this._viewerActor())
            return;
        if (this._cover === 'shown')
            this._syncClone();
        else
            actor.meta_window.activate(global.get_current_time());
    }

    _dropClone() {
        this._cloneSource?.disconnectObject(this);
        this._cloneSource = null;
        this._clone?.destroy();
        this._clone = null;
    }

    // On the shown cover: the viewer's picture on the primary monitor, in
    // place of the words, as soon as its window is there.
    _syncClone() {
        if (this._cover !== 'shown')
            return;
        const actor = this._viewerActor();
        if (actor === this._cloneSource)
            return;
        this._dropClone();
        const primary = this._covers.find(c => c.monitor.index === Main.layoutManager.primaryIndex) ?? this._covers[0];
        if (!primary)
            return;
        primary.box.visible = !actor;
        if (!actor)
            return;
        this._cloneSource = actor;
        this._clone = new Clutter.Clone({source: actor, width: primary.monitor.width, height: primary.monitor.height});
        primary.cover.add_child(this._clone);
        actor.connectObject('destroy', () => {
            this._cloneSource = null;
            this._clone?.destroy();
            this._clone = null;
            primary.box.visible = true;
        }, this);
    }

    // A monitor was added or removed: new covers, without letting go of the
    // input in between.
    _rebuild() {
        if (!this._cover)
            return;
        const old = this._group;
        const fresh = this._build(this._cover);
        Main.layoutManager.addTopChrome(fresh);
        Main.uiGroup.set_child_above_sibling(fresh, null);
        const grab = Main.pushModal(fresh, {actionMode: Shell.ActionMode.NONE});
        if (this._grab)
            Main.popModal(this._grab);
        Main.layoutManager.removeChrome(old);
        old.destroy();
        this._group = fresh;
        this._grab = grab;
        this._syncClone();
    }
}
