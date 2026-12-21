// Goldfish OS: the session starts on the desktop, never in GNOME's overview.
//
// Since GNOME Shell 50 the shell runs its startup animation into the overview
// before any extension is enabled (gnome-shell issue 8917). ArcMenu's
// hide-overview-on-startup (config/dconf/local.d/10-goldfish-startmenu)
// closes the overview when the startup completes, but only if ArcMenu was
// enabled before that; when the extensions are enabled later (a slow disk
// after boot), the overview stays open. Dash to Panel has the same code
// (dash-to-panel issue 2594). There is no setting for this.
//
// This extension closes the overview once per shell start: when the startup
// completes, or at once if it has completed already. Later enables (after
// the lock screen) change nothing, so an overview the user opens stays.
//
// It also covers the screen while the desktop layout of a person with a
// personal drive is switched (system/usr/lib/goldfish/goldfish_appearance.py,
// LayoutSwitch): Cover() lays a still picture of the screen over
// everything, as GNOME's screenshot tool does, so that the panel moving
// from the bottom to the top (or back) is not seen; Uncover() fades it out
// onto the new layout. A cover that is not taken away goes by itself
// after COVER_SECONDS. The cover outlives a disable while the session is
// unlocked: GNOME Shell disables and enables again every extension that
// was enabled after one it turns off (its "rebase"), so this extension is
// turned off and on while Dash to Panel is turned off under the cover.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

Gio._promisify(Shell.Screenshot.prototype, 'screenshot_stage_to_content');

const COVER_SECONDS = 6;
const FADE_IN_MS = 120;
const FADE_OUT_MS = 300;
const DBUS_PATH = '/io/github/wi_wissen/GoldfishOS/DesktopStart';
const DBUS_INTERFACE = `
<node>
  <interface name="io.github.wi_wissen.GoldfishOS.DesktopStart1">
    <method name="Cover"/>
    <method name="Uncover"/>
  </interface>
</node>`;

// Module scope: kept while the shell runs, also when the extension is
// disabled and enabled again.
let handled = false;
let cover = null;

class ScreenCover {
    constructor() {
        this._actor = null;
        this._timeoutId = 0;
        this._raiseId = 0;
    }

    async CoverAsync(_parameters, invocation) {
        try {
            await this._cover();
        } catch (e) {
            logError(e, 'Goldfish OS: no cover');
        }
        invocation.return_value(null);
    }

    Uncover() {
        this._uncover(true);
    }

    async _cover() {
        this._restartTimeout();
        if (this._actor)
            return;
        const actor = new St.Widget({
            reactive: true,
            opacity: 0,
            constraints: new Clutter.BindConstraint({
                source: global.stage,
                coordinate: Clutter.BindCoordinate.ALL,
            }),
        });
        this._actor = actor;
        try {
            const [content] = await new Shell.Screenshot().screenshot_stage_to_content();
            actor.set_content(content);
            actor.opacity = 255;
        } catch (e) {
            log(`Goldfish OS: the cover has no picture of the screen: ${e.message}`);
            actor.style = 'background-color: black;';
        }
        if (this._actor !== actor)   // uncovered while the picture was taken
            return;
        Main.layoutManager.addTopChrome(actor);
        // Above whatever an extension that is turned on adds later.
        this._raiseId = Main.layoutManager.uiGroup.connect('child-added', () =>
            Main.layoutManager.uiGroup.set_child_above_sibling(actor, null));
        if (actor.opacity < 255) {
            await new Promise(resolve => actor.ease({
                opacity: 255,
                duration: FADE_IN_MS,
                mode: Clutter.AnimationMode.EASE_OUT_QUAD,
                onStopped: resolve,
            }));
        }
    }

    _restartTimeout() {
        if (this._timeoutId)
            GLib.source_remove(this._timeoutId);
        this._timeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, COVER_SECONDS, () => {
            this._timeoutId = 0;
            this._uncover(true);
            return GLib.SOURCE_REMOVE;
        });
    }

    _uncover(fade) {
        if (this._timeoutId) {
            GLib.source_remove(this._timeoutId);
            this._timeoutId = 0;
        }
        const actor = this._actor;
        this._actor = null;
        if (!actor)
            return;
        if (this._raiseId) {
            Main.layoutManager.uiGroup.disconnect(this._raiseId);
            this._raiseId = 0;
        }
        actor.reactive = false;
        if (!fade || !actor.get_parent()) {
            actor.destroy();
            return;
        }
        actor.ease({
            opacity: 0,
            duration: FADE_OUT_MS,
            mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onStopped: () => actor.destroy(),
        });
    }

    destroy() {
        this._uncover(false);
    }
}

export default class DesktopStartExtension extends Extension {
    enable() {
        cover ??= new ScreenCover();
        this._dbus = Gio.DBusExportedObject.wrapJSObject(DBUS_INTERFACE, cover);
        this._dbus.export(Gio.DBus.session, DBUS_PATH);
        if (handled)
            return;
        handled = true;
        if (Main.layoutManager._startingUp) {
            this._startupId = Main.layoutManager.connect('startup-complete', () => {
                Main.layoutManager.disconnect(this._startupId);
                this._startupId = 0;
                Main.overview.hide();
            });
        } else {
            Main.overview.hide();
        }
    }

    disable() {
        this._dbus.unexport();
        this._dbus = null;
        if (Main.sessionMode.isLocked || Main.sessionMode.currentMode !== 'user') {
            cover.destroy();
            cover = null;
        }
        if (this._startupId) {   // disabled before the startup completed
            Main.layoutManager.disconnect(this._startupId);
            this._startupId = 0;
            handled = false;
        }
    }
}
