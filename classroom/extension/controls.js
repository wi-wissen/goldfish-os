// Goldfish OS, classroom management: the menu of the classroom indicator
// (extension.js) and what it tells about the blocks.
//
// While a controlling device is connected (property Connected), a click on the
// indicator opens "Melden": seven signs (Frage, Daumen hoch, Daumen runter, Fertig,
//     Pause, Bitte langsamer, Bitte schneller). A click raises the sign; a
//     click on the raised one (with the check mark) takes it back. The
//     teacher's app shows it on the device's tile.
// The sign goes to goldfish-classroomd with its D-Bus method SetSign; it
// accepts it only from the shared account and only while a controlling
// device is connected (goldfish_classroom_controls.py).
//
// The blocks (Internet, Webfilter, Netzlaufwerke, LocalSend, USB-Sticks, Mediengeräte) are shown
// apart from that, as GNOME shows its own states: one white symbolic icon
// per block that is on among the system indicators of the panel (network,
// volume, power), with GNOME Shell's Quick Settings API (SystemIndicator,
// QuickSettings.addExternalIndicator), and at the top of the
// Quick Settings menu, one row per block with the same icon and its name
// ("Internet gesperrt", "USB-Sticks gesperrt").
// Nothing there lifts a block. This holds with or without a controlling
// device: a block lasts until the device restarts.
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
import {QuickSettingsItem, SystemIndicator} from 'resource:///org/gnome/shell/ui/quickSettings.js';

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
// The blocks: key, property of goldfish-classroomd, icon, row in Quick
// Settings. Icons: Adwaita's offline network and Goldfish's own
// struck-through symbols (icons/blocks/).
const blockIcon = name => `io.github.wi_wissen.GoldfishOS.Classroom-${name}-symbolic`;
const BLOCKS = [
    ['internet', 'InternetBlocked', 'network-offline-symbolic', tr('Internet blocked', 'Internet gesperrt')],
    ['webfilter', 'WebfilterOn', blockIcon('webfilter'), tr('Web filter on', 'Webfilter an')],
    ['drives', 'DrivesLocked', blockIcon('drives-locked'), tr('Network drives locked', 'Netzlaufwerke gesperrt')],
    ['localsend', 'LocalSendBlocked', blockIcon('localsend-locked'), tr('LocalSend blocked', 'LocalSend gesperrt')],
    ['storage', 'StorageBlocked', blockIcon('storage-locked'), tr('USB sticks blocked', 'USB-Sticks gesperrt')],
    ['media', 'MediaBlocked', blockIcon('media-locked'), tr('Media devices blocked', 'Mediengeräte gesperrt')],
];
const N_COLUMNS = 2;    // the columns of the Quick Settings menu (quickSettings.js)

const TEXT = {
    signs: tr('Raise a sign', 'Melden'),
};

// The icons among the system indicators; for each, a row of its own at
// the top of the Quick Settings menu with the same icon and its name.
const BlockIndicator = GObject.registerClass(
class GoldfishClassroomBlockIndicator extends SystemIndicator {
    constructor() {
        super();
        this.name = 'goldfishClassroomBlocks';
        this._icons = {};
        this.rows = {};
        for (const [key, _property, icon, text] of BLOCKS) {
            this._icons[key] = this._addIndicator();
            this._icons[key].icon_name = icon;
            this._icons[key].visible = false;
            const row = new QuickSettingsItem({
                name: 'goldfishClassroomBlockRow',
                style_class: 'goldfish-classroom-block-row',
                reactive: false,
                can_focus: false,
                visible: false,
            });
            const box = new St.BoxLayout({style_class: 'goldfish-classroom-block-row-box'});
            box.add_child(new St.Icon({icon_name: icon, style_class: 'popup-menu-icon'}));
            box.add_child(new St.Label({text, y_align: Clutter.ActorAlign.CENTER}));
            row.set_child(box);
            this.rows[key] = row;
        }
        this.connect('destroy', () => Object.values(this.rows).forEach(row => row.destroy()));
    }

    show(on) {
        for (const [key] of BLOCKS) {
            this._icons[key].visible = on[key];
            this.rows[key].visible = on[key];
        }
    }
});

export class Controls {
    constructor(extension) {
        this._extension = extension;
        this._indicator = null;
        this._items = new Map();
        this._blockIndicator = null;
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
        const on = {};
        for (const [key, property] of BLOCKS)
            on[key] = get(property, false);
        const any = BLOCKS.some(([key]) => on[key]);
        const sign = get('Sign', '');

        if (indicator !== this._indicator) {
            this._indicator = indicator;
            this._items.clear();
            if (indicator)
                this._build(indicator);
        }
        if (indicator) {
            for (const [name, item] of this._items)
                item.setOrnament(name === sign ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
        }

        const quickSettings = Main.panel.statusArea.quickSettings;
        if (any && !this._blockIndicator && quickSettings) {
            this._blockIndicator = new BlockIndicator();
            quickSettings.addExternalIndicator(this._blockIndicator);
            const first = quickSettings.menu.getFirstItem();
            for (const [key] of BLOCKS)
                quickSettings.menu.insertItemBefore(this._blockIndicator.rows[key], first, N_COLUMNS);
        } else if (!any && this._blockIndicator) {
            this._blockIndicator.destroy();
            this._blockIndicator = null;
        }
        this._blockIndicator?.show(on);
    }

    _build(indicator) {
        const menu = indicator.menu;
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
