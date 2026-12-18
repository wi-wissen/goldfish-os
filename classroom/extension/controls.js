// Goldfish OS, classroom management: the menu of the classroom indicator
// (extension.js) and what it tells about the blocks.
//
// While a controlling device is connected (property Connected), a click on the
// indicator opens:
//   - the blocks, if any: "Internet ist gesperrt", "Laufwerke sind gesperrt"
//   - "Melden": seven signs (Frage, Daumen hoch, Daumen runter, Fertig,
//     Pause, Bitte langsamer, Bitte schneller). A click raises the sign; a
//     click on the raised one (with the check mark) takes it back. The
//     teacher's app shows it on the device's tile.
// The sign goes to goldfish-classroomd with its D-Bus method SetSign; it
// accepts it only from the shared account and only while a controlling
// device is connected (goldfish_classroom_controls.py).
//
// While no controlling device is connected but a block is still on (it
// lasts until the device restarts), a small indicator of its own shows the
// block, so the pupil always sees it.
//
// The signs' icons are Goldfish's own symbolic icons in the hicolor theme
// (classroom/icons/signs/), the same as in the app Klassenraum.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

const GERMAN = GLib.get_language_names().some(name => name.startsWith('de'));
const tr = (english, german) => GERMAN ? german : english;

// Same names and order as goldfish_classroom_signs.py.
export const SIGNS = [
    ['question', tr('Question', 'Frage')],
    ['thumbs-up', tr('Thumbs up', 'Daumen hoch')],
    ['thumbs-down', tr('Thumbs down', 'Daumen runter')],
    ['done', tr('Done', 'Fertig')],
    ['break', tr('Break', 'Pause')],
    ['slower', tr('Slower, please', 'Bitte langsamer')],
    ['faster', tr('Faster, please', 'Bitte schneller')],
];
const signIcon = name => `io.github.wi_wissen.GoldfishOS.Classroom-sign-${name}-symbolic`;
// The blocks' icons: Adwaita's offline network, and Goldfish's struck-through
// remote folder (icons/blocks/).
const INTERNET_ICON = 'network-offline-symbolic';
const DRIVES_ICON = 'io.github.wi_wissen.GoldfishOS.Classroom-drives-locked-symbolic';

// Two icons, one per block; each visible only while its block is on.
function blockIcons(box) {
    const icons = {};
    for (const [key, name] of [['internet', INTERNET_ICON], ['drives', DRIVES_ICON]]) {
        icons[key] = new St.Icon({
            icon_name: name,
            style_class: 'system-status-icon goldfish-classroom-block-icon',
            visible: false,
        });
        box.add_child(icons[key]);
    }
    return icons;
}

const TEXT = {
    internet: tr('Internet is blocked', 'Internet ist gesperrt'),
    drives: tr('Network drives are locked', 'Laufwerke sind gesperrt'),
    signs: tr('Raise a sign', 'Melden'),
};

const BlockIndicator = GObject.registerClass(
class GoldfishClassroomBlockIndicator extends PanelMenu.Button {
    _init() {
        super._init(0.5, 'Goldfish classroom blocks', true);
        this.reactive = false;
        const box = new St.BoxLayout({style_class: 'goldfish-classroom-indicator-box'});
        this._icons = blockIcons(box);
        this._label = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._label);
        this.add_child(box);
    }

    show(internet, drives) {
        this._icons.internet.visible = internet;
        this._icons.drives.visible = drives;
        this._label.text = [internet ? TEXT.internet : null, drives ? TEXT.drives : null]
            .filter(Boolean).join(' · ');
    }
});

export class Controls {
    constructor(extension) {
        this._extension = extension;
        this._indicator = null;
        this._items = new Map();
        this._blockIndicator = null;
        this._blockIcons = null;
    }

    // The proxy of goldfish-classroomd, or null; the classroom indicator
    // (shown while Viewed), or null.
    sync(proxy, indicator) {
        this._proxy = proxy;
        const get = (name, fallback) => {
            if (!proxy?.get_name_owner())
                return fallback;
            return proxy.get_cached_property(name)?.unpack() ?? fallback;
        };
        const internet = get('InternetBlocked', false);
        const drives = get('DrivesLocked', false);
        const sign = get('Sign', '');

        if (indicator !== this._indicator) {
            this._indicator = indicator;
            this._items.clear();
            this._blockIcons = null;
            if (indicator)
                this._build(indicator);
        }
        if (indicator) {
            this._internetItem.visible = internet;
            this._drivesItem.visible = drives;
            this._blockSeparator.visible = internet || drives;
            this._blockIcons.internet.visible = internet;
            this._blockIcons.drives.visible = drives;
            for (const [name, item] of this._items)
                item.setOrnament(name === sign ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
        }

        const ownIndicator = !indicator && (internet || drives);
        if (ownIndicator && !this._blockIndicator) {
            this._blockIndicator = new BlockIndicator();
            Main.panel.addToStatusArea(`${this._extension.uuid}-blocks`, this._blockIndicator, 0, 'right');
        } else if (!ownIndicator && this._blockIndicator) {
            this._blockIndicator.destroy();
            this._blockIndicator = null;
        }
        this._blockIndicator?.show(internet, drives);
    }

    _build(indicator) {
        // The marks of the blocks next to "Fernansicht aktiv", both if both are on.
        this._blockIcons = blockIcons(indicator.get_first_child());

        const menu = indicator.menu;
        this._internetItem = new PopupMenu.PopupImageMenuItem(TEXT.internet, INTERNET_ICON,
            {reactive: false, style_class: 'goldfish-classroom-block-item'});
        this._drivesItem = new PopupMenu.PopupImageMenuItem(TEXT.drives, DRIVES_ICON,
            {reactive: false, style_class: 'goldfish-classroom-block-item'});
        this._blockSeparator = new PopupMenu.PopupSeparatorMenuItem();
        menu.addMenuItem(this._internetItem);
        menu.addMenuItem(this._drivesItem);
        menu.addMenuItem(this._blockSeparator);
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem(TEXT.signs));
        for (const [name, label] of SIGNS) {
            const item = new PopupMenu.PopupImageMenuItem(label, signIcon(name));
            item.connect('activate', () => this._raise(name));
            menu.addMenuItem(item);
            this._items.set(name, item);
        }
    }

    _raise(name) {
        if (!this._proxy)
            return;
        const current = this._proxy.get_cached_property('Sign')?.unpack() ?? '';
        const sign = current === name ? '' : name;
        this._proxy.call('SetSign', new GLib.Variant('(s)', [sign]), Gio.DBusCallFlags.NONE, 5000, null,
            (proxy, result) => {
                try {
                    proxy.call_finish(result);
                } catch (e) {
                    console.warn(`goldfish-classroom: SetSign: ${e.message}`);
                }
            });
    }

    destroy() {
        this._blockIndicator?.destroy();
        this._blockIndicator = null;
        this._items.clear();
        this._indicator = null;
    }
}
