// Goldfish OS, classroom management: the teacher PC's side of "Bildschirm
// zeigen" in the taskbar.
//
// While the app Klassenraum shows this screen on pupil devices, its window
// is minimised (goldfish_classroom_show_app.py) and this indicator takes
// its place in the taskbar, where a pupil device shows "Fernansicht aktiv",
// in the orange of "Fernsteuerung aktiv": "Bildschirm wird gezeigt". A
// click opens a menu with "Zeigen beenden" and "Klassenraum öffnen".
//
// It follows the app's actions exported on the session bus (GApplication,
// org.gtk.Actions at the application's object path): "showing" (state: true
// while the screen is shown) and "show-end". Without the app, nothing.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

const APP_ID = 'io.github.wi_wissen.GoldfishOS.Classroom';
const APP_PATH = '/io/github/wi_wissen/GoldfishOS/Classroom';
const GERMAN = GLib.get_language_names().some(name => name.startsWith('de'));
const tr = (english, german) => GERMAN ? german : english;

const ShowIndicator = GObject.registerClass(
class GoldfishClassroomShowIndicator extends PanelMenu.Button {
    _init(actions) {
        super._init(0.5, 'Goldfish classroom showing', false);
        this.add_style_class_name('goldfish-classroom-controlled');
        const box = new St.BoxLayout({style_class: 'goldfish-classroom-indicator-box'});
        box.add_child(new St.Icon({
            icon_name: 'screen-shared-symbolic',
            style_class: 'system-status-icon goldfish-classroom-indicator-icon',
        }));
        box.add_child(new St.Label({
            text: tr('The screen is shown', 'Bildschirm wird gezeigt'),
            y_align: Clutter.ActorAlign.CENTER,
        }));
        this.add_child(box);
        const end = new PopupMenu.PopupImageMenuItem(tr('Stop showing', 'Zeigen beenden'), 'media-playback-stop-symbolic');
        end.connect('activate', () => actions.activate_action('show-end', null));
        this.menu.addMenuItem(end);
        const open = new PopupMenu.PopupImageMenuItem(tr('Open Klassenraum', 'Klassenraum öffnen'), `${APP_ID}-symbolic`);
        open.connect('activate', () => Shell.AppSystem.get_default().lookup_app(`${APP_ID}.desktop`)?.activate());
        this.menu.addMenuItem(open);
    }
});

export class TeacherShow {
    constructor(uuid) {
        this._uuid = uuid;
        this._actions = null;
        this._indicator = null;
        this._watch = Gio.bus_watch_name(Gio.BusType.SESSION, APP_ID, Gio.BusNameWatcherFlags.NONE,
            connection => this._appeared(connection), () => this._vanished());
    }

    _appeared(connection) {
        this._vanished();
        this._actions = Gio.DBusActionGroup.get(connection, APP_ID, APP_PATH);
        this._actions.connectObject(
            'action-added', () => this._sync(),
            'action-removed', () => this._sync(),
            'action-state-changed', () => this._sync(), this);
        // The group fills itself once something asks for it.
        this._actions.list_actions();
        this._sync();
    }

    _vanished() {
        this._actions?.disconnectObject(this);
        this._actions = null;
        this._sync();
    }

    _sync() {
        const actions = this._actions;
        const showing = !!actions?.has_action('showing') && actions.get_action_state('showing')?.unpack() === true;
        if (showing && !this._indicator) {
            this._indicator = new ShowIndicator(actions);
            Main.panel.addToStatusArea(`${this._uuid}-show`, this._indicator, 0, 'right');
        } else if (!showing && this._indicator) {
            this._indicator.destroy();
            this._indicator = null;
        }
    }

    destroy() {
        Gio.bus_unwatch_name(this._watch);
        this._actions?.disconnectObject(this);
        this._actions = null;
        this._indicator?.destroy();
        this._indicator = null;
    }
}
