// Goldfish OS, "My files" (goldfish-netdrives): the indicator in the panel.
//
// A view only. goldfish-netdrives owns the bus name below while it runs (in
// the session of schule, with a valid /etc/goldfish/config/netdrives.json)
// and tells this extension what to show, with the texts in the session's
// language. While the name has no owner, the extension adds nothing to the
// panel. Signed in: a green dot and the username; a click opens a menu with
// the drives, "Open files", "Appearance" (with a personal drive only), "Change password"
// (signed in to the school server only) and "Sign out". Not signed in: a grey dot and
// "Guest"; a click opens the sign-in window.

import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import Shell from 'gi://Shell';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

const BUS_NAME = 'io.github.wi_wissen.GoldfishOS.NetDrives';
const OBJECT_PATH = '/io/github/wi_wissen/GoldfishOS/NetDrives';
const INTERFACE = 'io.github.wi_wissen.GoldfishOS.NetDrives1';
const DESKTOP_FILE = `${BUS_NAME}.desktop`;

// Not signed in, a click opens the sign-in window instead of the menu.
class NetDrivesMenu extends PopupMenu.PopupMenu {
    toggle() {
        if (this.onGuestClick && !this.signedIn)
            this.onGuestClick();
        else
            super.toggle();
    }
}

const Indicator = GObject.registerClass(
class GoldfishNetDrivesIndicator extends PanelMenu.Button {
    _init() {
        super._init(0.5, 'Goldfish netdrives');
        this.setMenu(new NetDrivesMenu(this, 0.5, St.Side.TOP));
        this.menu.onGuestClick = () => this._showSignIn();

        const box = new St.BoxLayout({style_class: 'goldfish-netdrives-box'});
        this._dot = new St.Widget({
            style_class: 'goldfish-netdrives-dot',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._label = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._dot);
        box.add_child(this._label);
        this.add_child(box);
    }

    // Opened the way the start menu opens an app, so that the window gets
    // the keyboard focus (GNOME passes it an activation token); the running
    // goldfish-netdrives receives it as "activate" and shows its window.
    _showSignIn() {
        const app = Shell.AppSystem.get_default().lookup_app(DESKTOP_FILE);
        if (app)
            app.activate();
        else
            this._call('ShowSignIn', null);
    }

    // GApplication's standard ActivateAction with an activation token from
    // the shell, so that the window gets the keyboard focus (as a started
    // app does); the method of our interface if that fails.
    _activateAction(action, fallback) {
        const platform = {};
        try {
            const info = Gio.DesktopAppInfo.new(DESKTOP_FILE);
            const context = global.create_app_launch_context(global.get_current_time(), -1);
            const token = info ? context.get_startup_notify_id(info, []) : null;
            if (token)
                platform['activation-token'] = new GLib.Variant('s', token);
        } catch (e) {
            console.warn(`goldfish-netdrives: no activation token: ${e.message}`);
        }
        Gio.DBus.session.call(BUS_NAME, OBJECT_PATH, 'org.freedesktop.Application', 'ActivateAction',
            new GLib.Variant('(sava{sv})', [action, [], platform]),
            null, Gio.DBusCallFlags.NONE, -1, null, (connection, result) => {
                try {
                    connection.call_finish(result);
                } catch (e) {
                    this._call(fallback, null);
                }
            });
    }

    _call(method, parameters) {
        Gio.DBus.session.call(BUS_NAME, OBJECT_PATH, INTERFACE, method, parameters,
            null, Gio.DBusCallFlags.NONE, -1, null, null);
    }

    update(state) {
        const signedIn = state['signed-in']?.unpack() ?? false;
        this.menu.signedIn = signedIn;
        this._label.text = state['label']?.unpack() ?? '';
        if (signedIn) {
            this._dot.remove_style_class_name('guest');
            this.remove_style_class_name('goldfish-netdrives-guest');
        } else {
            this._dot.add_style_class_name('guest');
            this.add_style_class_name('goldfish-netdrives-guest');
            this.menu.close();
        }

        this.menu.removeAll();
        if (!signedIn)
            return;
        for (const [name, uri] of state['drives']?.recursiveUnpack() ?? []) {
            const item = new PopupMenu.PopupImageMenuItem(name, 'folder-remote-symbolic');
            item.connect('activate', () => this._call('OpenDrive', new GLib.Variant('(s)', [uri])));
            this.menu.addMenuItem(item);
        }
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const open = new PopupMenu.PopupMenuItem(state['open-label']?.unpack() ?? '');
        open.connect('activate', () => this._call('OpenDrive', new GLib.Variant('(s)', [''])));
        this.menu.addMenuItem(open);
        // Signed in to the school server: "Darstellung" and "Passwort ändern".
        const appearanceLabel = state['appearance-label']?.unpack() ?? '';
        if (appearanceLabel) {
            const appearance = new PopupMenu.PopupMenuItem(appearanceLabel);
            appearance.connect('activate', () => this._activateAction('appearance', 'ShowAppearance'));
            this.menu.addMenuItem(appearance);
        }
        const changeLabel = state['change-password-label']?.unpack() ?? '';
        if (changeLabel) {
            const change = new PopupMenu.PopupMenuItem(changeLabel);
            change.connect('activate', () => this._activateAction('change-password', 'ChangePassword'));
            this.menu.addMenuItem(change);
        }
        const signOut = new PopupMenu.PopupMenuItem(state['sign-out-label']?.unpack() ?? '');
        signOut.connect('activate', () => this._call('SignOut', null));
        this.menu.addMenuItem(signOut);
    }
});

export default class GoldfishNetDrivesExtension extends Extension {
    enable() {
        this._indicator = null;
        this._signalId = 0;
        this._watchId = Gio.bus_watch_name(Gio.BusType.SESSION, BUS_NAME,
            Gio.BusNameWatcherFlags.NONE,
            () => this._onAppeared(),
            () => this._removeIndicator());
    }

    disable() {
        Gio.bus_unwatch_name(this._watchId);
        this._watchId = 0;
        this._removeIndicator();
    }

    _onAppeared() {
        if (!this._signalId) {
            this._signalId = Gio.DBus.session.signal_subscribe(BUS_NAME, INTERFACE,
                'StateChanged', OBJECT_PATH, null, Gio.DBusSignalFlags.NONE,
                (_connection, _sender, _path, _interface, _signal, parameters) => {
                    this._show(parameters.deepUnpack()[0]);
                });
        }
        Gio.DBus.session.call(BUS_NAME, OBJECT_PATH, INTERFACE, 'GetState', null,
            new GLib.VariantType('(a{sv})'), Gio.DBusCallFlags.NONE, -1, null,
            (connection, result) => {
                try {
                    this._show(connection.call_finish(result).deepUnpack()[0]);
                } catch (e) {
                    console.warn(`goldfish-netdrives: no state: ${e.message}`);
                }
            });
    }

    _show(state) {
        if (!this._watchId)
            return;
        if (!this._indicator) {
            this._indicator = new Indicator();
            // In the right part of the panel, next to the clock (Dash to
            // Panel shows the right box in front of the clock).
            Main.panel.addToStatusArea(this.uuid, this._indicator, 0, 'right');
        }
        this._indicator.update(state);
    }

    _removeIndicator() {
        if (this._signalId) {
            Gio.DBus.session.signal_unsubscribe(this._signalId);
            this._signalId = 0;
        }
        this._indicator?.destroy();
        this._indicator = null;
    }
}
