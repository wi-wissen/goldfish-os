// Goldfish OS: "Power Off" and "Restart" as visible buttons on the login
// screen (GDM's greeter), at the bottom right next to its own buttons.
//
// Runs only in GNOME Shell's session mode "gdm" (metadata.json), and is
// switched on only in the login screen's dconf database
// (config/dconf/gdm.d/), never in an account's session.
//
// The buttons make the same calls as the power menu of the login screen
// (SystemActions of js/misc/systemActions.js, which asks gnome-session), so
// they follow the same rules: hidden when the action is not available, and
// without GNOME's 60-second confirmation dialog because logout-prompt is
// false for the login screen too (config/dconf/gdm.d/). The labels come
// from GNOME Shell's own translations (the same words as its end-session
// dialog), so they follow the system language.

import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as SystemActions from 'resource:///org/gnome/shell/misc/systemActions.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const C_ = (context, text) => GLib.dpgettext2('gnome-shell', context, text);

// The login dialog is created when the Shell has started up, possibly after
// the extension was enabled; wait for it (at most a minute).
const ATTACH_INTERVAL_MS = 250;
const ATTACH_TRIES = 240;

export default class GreeterPowerExtension extends Extension {
    enable() {
        this._actions = SystemActions.getDefault();
        this._box = new St.BoxLayout({style_class: 'goldfish-greeter-power'});
        this._box.add_child(this._makeButton(C_('button', 'Restart'), 'can-restart',
            () => this._actions.activateRestart()));
        this._box.add_child(this._makeButton(C_('button', 'Power Off'), 'can-power-off',
            () => this._actions.activatePowerOff()));

        let tries = 0;
        this._attachId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ATTACH_INTERVAL_MS, () => {
            // LoginDialog of js/gdm/loginDialog.js (gnome-shell 51): the row of
            // buttons at the bottom right (accessibility, login options).
            const group = Main.screenShield?._dialog?._bottomButtonGroup;
            if (group) {
                group.insert_child_at_index(this._box, 0);
                console.log('goldfish-greeter-power: buttons added to the login screen');
                this._attachId = 0;
                return GLib.SOURCE_REMOVE;
            }
            if (++tries >= ATTACH_TRIES) {
                console.error('goldfish-greeter-power: the login dialog was not found; no buttons');
                this._attachId = 0;
                return GLib.SOURCE_REMOVE;
            }
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        if (this._attachId) {
            GLib.source_remove(this._attachId);
            this._attachId = 0;
        }
        this._box?.destroy();
        this._box = null;
        this._actions = null;
    }

    _makeButton(label, property, activate) {
        const button = new St.Button({
            style_class: 'button goldfish-greeter-power-button',
            label,
            accessible_name: label,
            can_focus: true,
            reactive: true,
        });
        button.connect('clicked', activate);
        this._actions.bind_property(property, button, 'visible',
            GObject.BindingFlags.SYNC_CREATE);
        return button;
    }
}
