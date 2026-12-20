// TEST ONLY (classroom/tests/container-test.sh): reports what the classroom
// extension shows in the taskbar, so that the container test reads it
// instead of a screenshot. Not part of the image.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const UUID = 'goldfish-classroom@wi-wissen.github.io';
const OUT = '/tmp/goldfish-shell-probe.json';
const OPEN = '/tmp/goldfish-shell-probe-open';
// The overview the headless session starts in hides windows (for screenshots).
const NO_OVERVIEW = '/tmp/goldfish-shell-probe-no-overview';
// Closes the Shell's modal dialogs (e.g. the inhibit-shortcuts question).
const CLOSE_DIALOGS = '/tmp/goldfish-shell-probe-close-dialogs';

function texts(actor) {
    const found = [];
    const walk = a => {
        if (!a.visible)
            return;
        if (a instanceof St.Label && a.text)
            found.push(a.text);
        for (const child of a.get_children())
            walk(child);
    };
    walk(actor);
    return found;
}

export default class ProbeExtension extends Extension {
    enable() {
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 500, () => {
            this._report();
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        GLib.source_remove(this._timer);
    }

    _report() {
        const main = Main.panel.statusArea[UUID];
        // The blocks (controls.js): the icons among Quick Settings' system
        // indicators, the line at the top of its menu; the teacher PC's
        // "Bildschirm wird gezeigt" (teacher.js).
        const quickSettings = Main.panel.statusArea.quickSettings;
        const blockIndicator = quickSettings._indicators.get_children().find(c => c.name === 'goldfishClassroomBlocks');
        const grid = quickSettings.menu.getFirstItem()?.get_parent();
        const show = Main.panel.statusArea[`${UUID}-show`];
        const state = {indicator: null, controlled: false, icons: [], blocks: null, menu: null, open: false,
            block_icons: (blockIndicator?.get_children() ?? []).filter(c => c.visible).map(c => c.icon_name),
            blocks_placed: !!blockIndicator, show: show ? texts(show) : null,
            show_controlled: !!show?.has_style_class_name('goldfish-classroom-controlled')};
        const rows = (grid?.get_children() ?? []).filter(c => c.name === 'goldfishClassroomBlockRow' && c.visible);
        if (rows.length)
            state.blocks = rows.map(row => ({text: texts(row).join(' '),
                icon: row.get_child().get_first_child().icon_name}));
        if (Main.overview.visible && GLib.file_test(NO_OVERVIEW, GLib.FileTest.EXISTS))
            Main.overview.hide();
        if (main) {
            state.indicator = texts(main);
            // The pill "Fernsteuerung aktiv" (the panel button) and the visible icons in it (the
            // indicator's own, the mark of the blocks).
            const box = main.get_first_child();
            state.controlled = main.has_style_class_name('goldfish-classroom-controlled');
            state.icons = (box?.get_children() ?? []).filter(c => c instanceof St.Icon && c.visible)
                .map(c => c.icon_name);
            const wantOpen = GLib.file_test(OPEN, GLib.FileTest.EXISTS);
            if (wantOpen && !main.menu.isOpen)
                main.menu.open();
            else if (!wantOpen && main.menu.isOpen)
                main.menu.close();
            state.open = main.menu.isOpen;
            state.menu = main.menu._getMenuItems().filter(i => i.visible).map(i => ({
                text: i.label?.text ?? '',
                ornament: i._ornament ?? null,
                reactive: i.reactive,
                icon: i._icon?.icon_name ?? null,
            }));
        }
        // The Shell's modal dialogs (their words) and the windows with the
        // app the Shell matched them to (its desktop file ID).
        const dialogs = Main.layoutManager.modalDialogGroup.get_children().filter(d => d.visible);
        if (dialogs.length && GLib.file_test(CLOSE_DIALOGS, GLib.FileTest.EXISTS))
            dialogs.forEach(d => d.close?.());
        state.dialogs = dialogs.map(d => texts(d));
        const tracker = Shell.WindowTracker.get_default();
        state.windows = global.get_window_actors().map(a => a.meta_window).map(w => ({
            title: w.get_title(), wayland_app_id: w.get_wm_class(),
            app: tracker.get_window_app(w)?.get_id() ?? null,
        }));
        const bytes = new TextEncoder().encode(JSON.stringify(state));
        Gio.File.new_for_path(OUT).replace_contents(bytes, null, false, Gio.FileCreateFlags.REPLACE_DESTINATION,
            null);
    }
}
