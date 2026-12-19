PAGE = {
    "path": "classroom/show/", "order": 70, "group": "classroom", "images": "img/classroom/",
    "nav": ("Bildschirm zeigen", "Showing the screen"),
    "summary": (
        "Der Lehrerrechner zeigt seinen Bildschirm auf den Geräten des Raums.",
        "The teacher PC shows its screen on the devices of the room."),
    "title": ("Bildschirm zeigen – Goldfish OS", "Showing the screen – Goldfish OS"),
    "description": (
        "Bildschirm zeigen in Goldfish OS: Der Lehrerrechner zeigt seinen Bildschirm auf allen Geräten des Raums oder auf einem, im Vollbild oder im Fenster.",
        "Showing the screen in Goldfish OS: the teacher PC shows its screen on all devices of the room or on one, full screen or in a window."),
    "h1": ("Bildschirm <em>zeigen</em>.", "<em>Showing</em> the screen."),
    "lead": (
        "Der Lehrerrechner zeigt seinen Bildschirm auf den Geräten des Raums: im Vollbild oder im Fenster, allen oder einem Gerät. Nur Bild, kein Ton.",
        "The teacher PC shows its screen on the devices of the room: full screen or in a window, to all or to one device. Picture only, no sound."),
    "sections": [
        {
            "id": "show", "eyebrow": ("Am Lehrerrechner", "At the teacher PC"),
            "heading": ("Zeigen und beenden", "Show and end"),
            "intro": (
                "In der App <a href=\"{classroom}\">Klassenraum</a>. Gezeigt wird der ganze Bildschirm des Lehrerrechners, auch die App Klassenraum selbst.",
                "In the app <a href=\"{classroom}\">Klassenraum</a>. The whole screen of the teacher PC is shown, the app Klassenraum itself included."),
            "steps": [
                {
                    "id": "show-start", "title": ("Zeigen", "Show"),
                    "tag": ("Alle oder eines", "All or one"),
                    "text": (
                        "<p>Rechts in <strong>Alle Geräte</strong>: unter <strong>Zeigen als</strong> <em>Vollbild</em> oder <em>Fenster</em> wählen, dann <strong>Bildschirm zeigen</strong>. Die Wahl gilt bis zum Abmelden.</p>\n<p>Für ein einzelnes Gerät: <strong>Bildschirm zeigen</strong> oder <strong>Im Fenster zeigen</strong> im Menü seiner Kachel. In einem schmalen Fenster stehen die Einträge oben im Menü <strong>Geräte</strong>.</p>",
                        "<p>At the right, in <strong>Alle Geräte</strong>: choose <em>Vollbild</em> or <em>Fenster</em> in <strong>Zeigen als</strong>, then <strong>Bildschirm zeigen</strong>. The choice stays until logging out.</p>\n<p>For a single device: <strong>Bildschirm zeigen</strong> or <strong>Im Fenster zeigen</strong> in the menu of its tile. In a narrow window the entries are in the menu <strong>Geräte</strong> at the top.</p>"),
                    "shots": [{
                        "img": "show-sidebar", "src": "classroom-sidebar", "crop": "window",
                        "alt": ("App Klassenraum: rechts neben den Kacheln die Leiste Alle Geräte mit den Gruppen Sperren, Zeigen (Zeigen als Vollbild, Bildschirm zeigen), Meldungen und Gerätesteuerung.",
                                "App Klassenraum: at the right of the tiles the pane Alle Geräte with the groups Sperren, Zeigen (Zeigen als Vollbild, Bildschirm zeigen), Meldungen and Gerätesteuerung."),
                        "caption": ("Die Leiste <em>Alle Geräte</em>.", "The pane <em>Alle Geräte</em>."),
                    }],
                },
                {
                    "id": "show-end", "title": ("Beenden", "End"),
                    "text": (
                        "<p>Beim Start wird die App minimiert, damit die Klasse die Kacheln nicht sieht. Solange gezeigt wird, steht unten in der Taskleiste orange <strong>Bildschirm wird gezeigt</strong>; die Kacheln der Geräte tragen ein Zeichen.</p>\n<p>Ein Klick darauf und <strong>Zeigen beenden</strong> hört auf, ebenso <strong>Zeigen beenden</strong> in <em>Alle Geräte</em>, das dort während des Zeigens als Einziges unter <em>Zeigen</em> steht. Die App schließen, abmelden oder neu starten beendet es auch.</p>",
                        "<p>At the start the app is minimised, so the class does not see the tiles. While showing, the taskbar says <strong>Bildschirm wird gezeigt</strong> in orange; the tiles of the devices carry a mark.</p>\n<p>A click on it and <strong>Zeigen beenden</strong> stops it, as does <strong>Zeigen beenden</strong> in <em>Alle Geräte</em>, the only entry under <em>Zeigen</em> while showing. Closing the app, logging out or restarting ends it too.</p>"),
                    "shots": [{
                        "img": "show-indicator-menu", "src": "show-indicator-menu", "crop": [1180, 900, 740, 180],
                        "alt": ("Die Taskleiste des Lehrerrechners: orange Bildschirm wird gezeigt, darüber das Menü mit Zeigen beenden.",
                                "The teacher PC's taskbar: the orange Bildschirm wird gezeigt with its menu Zeigen beenden."),
                        "caption": ("<em>Bildschirm wird gezeigt</em> in der Taskleiste.", "<em>Bildschirm wird gezeigt</em> in the taskbar."),
                    }],
                },
            ],
        },
        {
            "id": "pupils", "eyebrow": ("Am Schülergerät", "At the pupil device"),
            "heading": ("Was Schüler:innen sehen", "What pupils see"),
            "cards": [
                {
                    "title": ("Vollbild", "Full screen"),
                    "shots": [{
                        "img": "show-fullscreen", "src": "show-fullscreen",
                        "alt": ("Schülergerät: Der ganze Bildschirm zeigt den Bildschirm des Lehrerrechners.",
                                "Pupil device: the whole screen shows the screen of the teacher PC."),
                        "caption": ("Der Bildschirm des Lehrerrechners füllt den Bildschirm.", "The teacher PC's screen fills the screen."),
                    }],
                    "text": (
                        "<p>Wie beim Sperren: Maus und Tastatur ruhen, schließen geht nicht. Danach ist alles wie vorher; ein gesperrtes Gerät ist wieder gesperrt.</p>",
                        "<p>As with locking: mouse and keyboard rest, it cannot be closed. Afterwards everything is as before; a locked device is locked again.</p>"),
                },
                {
                    "title": ("Fenster", "Window"),
                    "shots": [{
                        "img": "show-window", "src": "show-window",
                        "alt": ("Schülergerät: Ein Fenster mit dem Titel Lehrerrechner zeigt den Bildschirm des Lehrerrechners, daneben die eigene Arbeit.",
                                "Pupil device: a window titled Lehrerrechner shows the screen of the teacher PC, next to the pupil's own work."),
                        "caption": ("Das Fenster <em>Lehrerrechner</em>.", "The window <em>Lehrerrechner</em>."),
                    }],
                    "text": (
                        "<p>Ein Fenster zum Verschieben, Vergrößern, Verkleinern und Schließen, neben der eigenen Arbeit. Wer es schließt, bekommt es beim nächsten Zeigen wieder.</p>",
                        "<p>A window to move, resize, minimise and close, next to the pupil's own work. Whoever closes it gets it again at the next showing.</p>"),
                },
            ],
            "note": (
                "Übertragen wird nur, was sich ändert, über die Verbindung der App Klassenraum; ein Schülergerät kann das Zeigen nicht selbst starten. Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen.",
                "Only what changes is sent, over the connection of the app Klassenraum; a pupil device cannot start showing itself. The screenshots come from the automatic test in virtual machines."),
        },
    ],
}
