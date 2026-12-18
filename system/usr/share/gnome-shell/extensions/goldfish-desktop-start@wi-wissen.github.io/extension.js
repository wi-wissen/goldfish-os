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

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Module scope: kept while the shell runs, also when the extension is
// disabled and enabled again.
let handled = false;

export default class DesktopStartExtension extends Extension {
    enable() {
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
        if (this._startupId) {   // disabled before the startup completed
            Main.layoutManager.disconnect(this._startupId);
            this._startupId = 0;
            handled = false;
        }
    }
}
