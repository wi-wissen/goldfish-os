// Goldfish OS: after a night asleep nobody sees the session of the day before.
//
// The cover goes over every screen before the device sleeps. After waking
// up it goes at once if the session is of today. Otherwise it stays, and
// goldfish-day --woke (goldfish-day-sleep.service) restarts the device
// behind it.
//
// The decision is made here, by the rule of goldfish_day.py (is_old()), with
// two notes of goldfish-day in /run/goldfish/day.json. It does not wait for
// the service: if that has failed, somebody would sit before a cover. If the
// restart does not come, or anything here goes wrong, the session is shown.
// An error of ours must never cost anybody's work of today.
//
// Only where device.json has "daily_restart": true; without it the device
// sleeps and wakes up as if this extension were not there.
// Only for the shared account; admin has GNOME's lock screen.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as LoginManager from 'resource:///org/gnome/shell/misc/loginManager.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const STATE = '/run/goldfish/day.json';
const DEVICE = '/etc/goldfish/config/device.json';
const UNSURE_SECONDS = 12 * 3600;   // as in goldfish_day.py
const RESTART_SECONDS = 40;         // then the session is shown after all
// GNOME 51 draws nothing any more once the device is about to sleep (seen in
// the VM test); it switches the screen off instead, and the first picture
// after waking up has the cover. So the sleep waits until the screen is off.
const OFF_MS = 1500;
// The screen has two or three buffers. After waking up the cover is drawn into
// all of them, or the old picture could come back when the session ends.
const PAINTS = 5;

const german = GLib.get_language_names().some(name => name.startsWith('de'));
const TEXT = german ? 'Neuer Tag: Das Gerät startet neu …' : 'A new day: the device is restarting …';

function read(path) {
    const [, bytes] = GLib.file_get_contents(path);
    return new TextDecoder().decode(bytes);
}

function day(seconds) {
    return Number(GLib.DateTime.new_from_unix_local(Math.floor(seconds)).format('%Y%m%d'));
}

// Read each time: Device setup can change it while the session runs.
function isWanted() {
    try {
        return JSON.parse(read(DEVICE)).daily_restart === true;
    } catch {
        return false;
    }
}

function isOld() {
    const uptime = Number(read('/proc/uptime').split(' ')[0]);   // with the time asleep
    const now = GLib.get_real_time() / 1e6;
    if (!(uptime > 0) || day(now - uptime) >= day(now))
        return false;
    const state = JSON.parse(read(STATE));
    return state.used === true && (state.clock === true || uptime >= UNSURE_SECONDS);
}

export default class GoldfishDayExtension extends Extension {
    enable() {
        this._cover ??= null;       // still there if it waits for the restart, see disable()
        this._timeoutId ??= 0;
        this._inhibitor = null;
        this._paintId = this._releaseId = 0;
        if (GLib.get_user_name() !== 'schule')
            return;
        this._cancellable = new Gio.Cancellable();
        this._login = LoginManager.getLoginManager();
        this._login.connectObject('prepare-for-sleep', (_login, sleeping) => {
            if (sleeping)
                this._sleep();
            else
                this._wake();
        }, this);
        this._inhibit();
    }

    disable() {
        this._cancellable?.cancel();
        this._cancellable = null;
        this._login?.disconnectObject(this);
        this._login = null;
        // GNOME Shell disables its extensions when the session ends, too: while
        // the device restarts, the old session must not be seen behind.
        if (!this._timeoutId)
            this._uncover();
        this._stopPainting();
        this._release();
    }

    // Holds the sleep back for a moment, until the screen is off.
    async _inhibit() {
        try {
            const inhibitor = await this._login.inhibit('Goldfish OS covers the screen', this._cancellable);
            if (this._cancellable && !this._inhibitor)
                this._inhibitor = inhibitor;
            else
                inhibitor.close(null);
        } catch (e) {
            if (!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.CANCELLED))
                console.warn(`goldfish-day: ${e.message}`);
        }
    }

    _release() {
        if (this._releaseId)
            GLib.source_remove(this._releaseId);
        this._releaseId = 0;
        this._inhibitor?.close(null);
        this._inhibitor = null;
    }

    _sleep() {
        this._stopPainting();
        if (this._timeoutId)
            GLib.source_remove(this._timeoutId);
        this._timeoutId = 0;
        if (!isWanted()) {
            this._uncover();
            this._release();
            return;
        }
        try {
            this._show();
        } catch (e) {
            console.warn(`goldfish-day: no cover: ${e.message}`);
            this._release();
            return;
        }
        this._releaseId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, OFF_MS, () => {
            this._releaseId = 0;
            this._release();
            return GLib.SOURCE_REMOVE;
        });
    }

    _stopPainting() {
        if (this._paintId)
            global.stage.disconnect(this._paintId);
        this._paintId = 0;
    }

    _fillBuffers() {
        this._stopPainting();
        let left = PAINTS * Main.layoutManager.monitors.length;
        this._paintId = global.stage.connect('after-paint', () => {
            if (--left <= 0) {
                this._stopPainting();
                return;
            }
            // Not from within the painting.
            GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
                this._cover?.actor.queue_redraw();
                return GLib.SOURCE_REMOVE;
            });
        });
        this._cover.actor.queue_redraw();
    }

    _wake() {
        this._inhibit();
        let old = false;
        try {
            old = isOld();
        } catch (e) {
            console.warn(`goldfish-day: the session counts as today's: ${e.message}`);
        }
        if (!old || !this._cover) {
            this._uncover();
            return;
        }
        this._cover.label.visible = true;
        this._fillBuffers();
        this._timeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, RESTART_SECONDS, () => {
            this._timeoutId = 0;
            console.warn('goldfish-day: the session is of an earlier day, but the restart did not come');
            this._uncover();
            return GLib.SOURCE_REMOVE;
        });
    }

    _show() {
        if (this._cover)
            return;
        const actor = new St.Widget({
            style: 'background-color: #1B2B4B;',
            reactive: true,
            can_focus: true,
            layout_manager: new Clutter.BinLayout(),
            constraints: new Clutter.BindConstraint({
                source: global.stage,
                coordinate: Clutter.BindCoordinate.ALL,
            }),
        });
        // In the middle of the primary screen, only if it stays.
        const monitor = Main.layoutManager.primaryMonitor;
        const label = new St.Label({
            text: TEXT,
            style: 'color: #F2F4F8; font-size: 18pt;',
            visible: false,
            x_expand: true,
            y_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
        });
        const box = new St.Widget({layout_manager: new Clutter.BinLayout()});
        if (monitor) {
            box.set_size(monitor.width, monitor.height);
            box.translation_x = monitor.x;
            box.translation_y = monitor.y;
        }
        box.x_align = Clutter.ActorAlign.START;
        box.y_align = Clutter.ActorAlign.START;
        box.add_child(label);
        actor.add_child(box);
        for (const signal of ['button-press-event', 'button-release-event', 'key-press-event',
            'key-release-event', 'scroll-event', 'touch-event', 'motion-event'])
            actor.connect(signal, () => Clutter.EVENT_STOP);
        Main.layoutManager.addTopChrome(actor);
        const raise = () => Main.uiGroup.set_child_above_sibling(actor, null);
        raise();
        this._cover = {actor, label, raiseId: Main.uiGroup.connect('child-added', raise), grab: null};
        this._cover.grab = Main.pushModal(actor, {actionMode: Shell.ActionMode.NONE});
        Main.messageTray.bannerBlocked = true;
    }

    _uncover() {
        if (this._timeoutId) {
            GLib.source_remove(this._timeoutId);
            this._timeoutId = 0;
        }
        if (!this._cover)
            return;
        const {actor, raiseId, grab} = this._cover;
        this._cover = null;
        Main.uiGroup.disconnect(raiseId);
        if (grab)
            Main.popModal(grab);
        Main.layoutManager.removeChrome(actor);
        actor.destroy();
        Main.messageTray.bannerBlocked = false;
    }
}
