// Goldfish OS: a power button on the login screen (GDM's greeter), round
// like GNOME's accessibility button and directly to its left, as Windows
// shows it. A click opens a small menu upwards with "Power Off" and
// "Restart".
//
// Runs only in GNOME Shell's session mode "gdm" (metadata.json), and is
// switched on only in the login screen's dconf database
// (config/dconf/gdm.d/), never in an account's session.
//
// The entries make the same calls as the power menu of the login screen
// (SystemActions of js/misc/systemActions.js, which asks gnome-session), so
// they follow the same rules: hidden when the action is not available, and
// without GNOME's 60-second confirmation dialog because logout-prompt is
// false for the login screen too (config/dconf/gdm.d/). The labels come
// from GNOME Shell's own translations (the same words as its end-session
// dialog), so they follow the system language.
//
// The power entry of the top bar's system menu stays: hiding it would mean
// changing private parts of the quick settings, which GNOME offers no
// public way for.

import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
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
        const label = C_('button', 'Power Off');
        // The style of the accessibility button (gnome-shell 51's theme,
        // _login-lock.scss: round icon buttons are login-dialog-button with
        // one of a few classes, a11y-button among them).
        this._button = new St.Button({
            style_class: 'login-dialog-button a11y-button goldfish-greeter-power-button',
            icon_name: 'system-shutdown-symbolic',
            accessible_name: label,
            button_mask: St.ButtonMask.PRIMARY | St.ButtonMask.SECONDARY,
            can_focus: true,
            reactive: true,
        });

        // The menu opens upwards (its arrow on the bottom side).
        this._menu = new PopupMenu.PopupMenu(this._button, 0.5, St.Side.BOTTOM);
        this._addItem(label, 'can-power-off', () => this._actions.activatePowerOff());
        this._addItem(C_('button', 'Restart'), 'can-restart', () => this._actions.activateRestart());
        Main.uiGroup.add_child(this._menu.actor);
        this._menu.actor.hide();
        this._menu.connect('open-state-changed', (menu, isOpen) => {
            if (isOpen)
                this._button.add_style_pseudo_class('active');
            else
                this._button.remove_style_pseudo_class('active');
        });
        global.focus_manager.add_group(this._menu.actor);
        this._manager = new PopupMenu.PopupMenuManager(this._button,
            {actionMode: Shell.ActionMode.NONE});
        this._manager.addMenu(this._menu);
        this._button.connect('clicked', () => this._menu.toggle());

        let tries = 0;
        this._attachId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, ATTACH_INTERVAL_MS, () => {
            // LoginDialog of js/gdm/loginDialog.js (gnome-shell 51): the row of
            // buttons at the bottom right (login options, accessibility).
            const group = Main.screenShield?._dialog?._bottomButtonGroup;
            if (group) {
                this._attach(group);
                this._attachId = 0;
                return GLib.SOURCE_REMOVE;
            }
            if (++tries >= ATTACH_TRIES) {
                console.error('goldfish-greeter-power: the login dialog was not found; no power button');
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
        this._menu?.destroy();
        this._menu = null;
        this._manager = null;
        this._button?.destroy();
        this._button = null;
        this._actions = null;
        this._lastPosition = null;
    }

    _addItem(label, property, activate) {
        const item = new PopupMenu.PopupMenuItem(label);
        item.connect('activate', activate);
        this._actions.bind_property(property, item, 'visible',
            GObject.BindingFlags.SYNC_CREATE);
        this._menu.addMenuItem(item);
    }

    _attach(group) {
        // Directly left of the accessibility button.
        const a11y = group.get_children().find(child =>
            child !== this._button && child.has_style_class_name?.('a11y-button'));
        if (a11y)
            group.insert_child_below(this._button, a11y);
        else
            group.insert_child_at_index(this._button, 0);
        console.log('goldfish-greeter-power: power button added to the login screen');
        // Where the button is on the screen, for the VM test (which clicks
        // it; the button has no text to find).
        const report = () => {
            if (!this._button?.mapped)
                return;
            const [x, y] = this._button.get_transformed_position();
            const [w, h] = this._button.get_transformed_size();
            const position = `${Math.round(x + w / 2)} ${Math.round(y + h / 2)}`;
            if (position !== this._lastPosition) {
                this._lastPosition = position;
                console.log(`goldfish-greeter-power: button centre at ${position}`);
            }
        };
        this._button.connect('notify::allocation', report);
        this._button.connect('notify::mapped', report);
        group.connect('notify::allocation', report);
    }
}
