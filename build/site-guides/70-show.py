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
                        "<p>Menü <strong>Geräte</strong>: <strong>Bildschirm zeigen</strong> für das Vollbild, <strong>Im Fenster zeigen</strong> für ein Fenster.</p>\n<p>Für ein einzelnes Gerät stehen dieselben Einträge im Menü seiner Kachel.</p>",
                        "<p>Menu <strong>Geräte</strong>: <strong>Bildschirm zeigen</strong> for full screen, <strong>Im Fenster zeigen</strong> for a window.</p>\n<p>For a single device the same entries are in the menu of its tile.</p>"),
                    "shots": [{
                        "img": "show-menu", "src": "show-menu", "crop": "window",
                        "alt": ("App Klassenraum: Das Menü Geräte ist offen, darin die Einträge Bildschirm zeigen und Im Fenster zeigen.",
                                "App Klassenraum: the menu Geräte is open with the entries Bildschirm zeigen and Im Fenster zeigen."),
                        "caption": ("Das Menü <em>Geräte</em>.", "The menu <em>Geräte</em>."),
                    }],
                },
                {
                    "id": "show-end", "title": ("Beenden", "End"),
                    "text": (
                        "<p>Beim Start wird die App minimiert, damit die Klasse die Kacheln nicht sieht. Solange gezeigt wird, steht unten in der Taskleiste orange <strong>Bildschirm wird gezeigt</strong>; die Kacheln der Geräte tragen ein Zeichen.</p>\n<p>Ein Klick darauf und <strong>Zeigen beenden</strong> hört auf, ebenso <strong>Zeigen beenden</strong> unter <em>Geräte</em>. Die App schließen, abmelden oder neu starten beendet es auch.</p>",
                        "<p>At the start the app is minimised, so the class does not see the tiles. While showing, the taskbar says <strong>Bildschirm wird gezeigt</strong> in orange; the tiles of the devices carry a mark.</p>\n<p>A click on it and <strong>Zeigen beenden</strong> stops it, as does <strong>Zeigen beenden</strong> in <em>Geräte</em>. Closing the app, logging out or restarting ends it too.</p>"),
                    "shots": [{
                        "img": "show-indicator-menu", "src": "show-indicator-menu", "crop": [0, 0, 1280, 800],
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
