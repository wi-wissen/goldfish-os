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
        "Der Lehrerrechner zeigt seinen Bildschirm auf allen Geräten des Raums oder auf einem, im Vollbild oder im Fenster. Übertragen wird nur das Bild, kein Ton.",
        "The teacher PC shows its screen on all devices of the room or on one, full screen or in a window. Only the picture is sent, no sound."),
    "sections": [
        {
            "id": "show", "eyebrow": ("Am Lehrerrechner", "At the teacher PC"),
            "heading": ("Zeigen und beenden", "Show and end"),
            "intro": (
                "Die App <a href=\"{classroom}\">Klassenraum</a> öffnen. Gezeigt wird der ganze Bildschirm des Lehrerrechners, auch die App Klassenraum selbst.",
                "Open the app <a href=\"{classroom}\">Classroom</a>. The whole screen of the teacher PC is shown, the app Classroom itself included."),
            "steps": [
                {
                    "id": "show-start", "title": ("Zeigen", "Show"),
                    "tag": ("Alle oder eines", "All or one"),
                    "text": (
                        "<p>Rechts in der Leiste <strong>Alle Geräte</strong> unter <strong>Zeigen als</strong> <em>Vollbild</em> oder <em>Fenster</em> wählen. Dann auf <strong>Bildschirm zeigen</strong> klicken. Die Wahl gilt bis zum Abmelden.</p>\n<p>Für ein einzelnes Gerät im Menü seiner Kachel auf <strong>Bildschirm zeigen</strong> oder <strong>Im Fenster zeigen</strong> klicken.</p>\n<p>In einem schmalen Fenster stehen die Einträge oben im Menü <strong>Geräte</strong>.</p>",
                        "<p>At the right, in the pane <strong>All devices</strong> (Alle Geräte), choose <em>Full screen</em> (Vollbild) or <em>Window</em> (Fenster) under <strong>Show as</strong> (Zeigen als). Then click <strong>Show screen</strong> (Bildschirm zeigen). The choice stays until logging out.</p>\n<p>For a single device click <strong>Show screen</strong> or <strong>Show in a window</strong> (Im Fenster zeigen) in the menu of its tile.</p>\n<p>In a narrow window the entries are in the menu <strong>Devices</strong> (Geräte) at the top.</p>"),
                    "shots": [{
                        "img": "show-sidebar", "src": "classroom-sidebar", "crop": "window",
                        "alt": ("App Klassenraum: rechts neben den Kacheln die Leiste Alle Geräte mit den Gruppen Sperren, Zeigen (Zeigen als Vollbild, Bildschirm zeigen), Meldungen und Gerätesteuerung.",
                                "App Klassenraum: at the right of the tiles the pane Alle Geräte with the groups Sperren, Zeigen (Zeigen als Vollbild, Bildschirm zeigen), Meldungen and Gerätesteuerung."),
                        "caption": ("Die Leiste <em>Alle Geräte</em>.", "The pane <em>All devices</em>."),
                    }],
                },
                {
                    "id": "show-end", "title": ("Beenden", "End"),
                    "text": (
                        "<p>Beim Zeigen wird die App minimiert. So sieht die Klasse die Kacheln nicht. In der Taskleiste steht orange <strong>Bildschirm wird gezeigt</strong>. Die Kacheln der Geräte tragen ein Zeichen.</p>\n<p>Zum Beenden in der Taskleiste auf <strong>Bildschirm wird gezeigt</strong> klicken, dann auf <strong>Zeigen beenden</strong>. <strong>Zeigen beenden</strong> steht auch in der Leiste <em>Alle Geräte</em> unter <em>Zeigen</em>.</p>\n<p>Das Zeigen endet auch, wenn die App geschlossen wird, beim Abmelden und beim Neustart.</p>",
                        "<p>While showing, the app is minimised. So the class does not see the tiles. The taskbar says <strong>The screen is shown</strong> (Bildschirm wird gezeigt) in orange. The tiles of the devices carry a mark.</p>\n<p>To end it, click <strong>The screen is shown</strong> in the taskbar, then <strong>Stop showing</strong> (Zeigen beenden). <strong>Stop showing</strong> is also in the pane <em>All devices</em> under <em>Show</em> (Zeigen).</p>\n<p>Showing also ends when the app is closed, at logging out and at a restart.</p>"),
                    "shots": [{
                        "img": "show-indicator-menu", "src": "show-indicator-menu", "crop": [1180, 900, 740, 180],
                        "alt": ("Die Taskleiste des Lehrerrechners: orange Bildschirm wird gezeigt, darüber das Menü mit Zeigen beenden.",
                                "The teacher PC's taskbar: the orange Bildschirm wird gezeigt with its menu Zeigen beenden."),
                        "caption": ("<em>Bildschirm wird gezeigt</em> in der Taskleiste.", "<em>The screen is shown</em> in the taskbar."),
                    }],
                },
            ],
        },
        {
            "id": "pupils", "eyebrow": (
                                "Auf den Geräten der Klasse",
                                "On the devices of the class"),
            "heading": ("Was Schüler:innen sehen", "What pupils see"),
            "cards": [
                {
                    "title": ("Vollbild", "Full screen"),
                    "shots": [{
                        "img": "show-fullscreen", "src": "show-fullscreen",
                        "alt": ("Gerät der Klasse: Der ganze Bildschirm zeigt den Bildschirm des Lehrerrechners.",
                                "Pupil device: the whole screen shows the screen of the teacher PC."),
                        "caption": ("Der Bildschirm des Lehrerrechners füllt den Bildschirm.", "The teacher PC's screen fills the screen."),
                    }],
                    "text": (
                        "<p>Maus und Tastatur reagieren nicht, wie beim Sperren. Das Bild lässt sich nicht schließen. Danach ist alles wie vorher. Ein gesperrtes Gerät ist wieder gesperrt.</p>",
                        "<p>Mouse and keyboard do not respond, as with locking. The picture cannot be closed. Afterwards everything is as before. A locked device is locked again.</p>"),
                },
                {
                    "title": ("Fenster", "Window"),
                    "shots": [{
                        "img": "show-window", "src": "show-window",
                        "alt": ("Gerät der Klasse: Ein Fenster mit dem Titel Lehrerrechner zeigt den Bildschirm des Lehrerrechners, daneben die eigene Arbeit.",
                                "Pupil device: a window titled Lehrerrechner shows the screen of the teacher PC, next to the pupil's own work."),
                        "caption": ("Das Fenster <em>Lehrerrechner</em>.", "The window <em>Teacher PC</em> (Lehrerrechner)."),
                    }],
                    "text": (
                        "<p>Das Fenster steht neben der eigenen Arbeit. Es lässt sich verschieben, vergrößern, verkleinern und schließen. Beim nächsten Zeigen öffnet es sich wieder.</p>",
                        "<p>The window is next to the pupil's own work. It can be moved, resized, minimised and closed. At the next showing it opens again.</p>"),
                },
            ],
            "note": (
                "Übertragen wird nur, was sich auf dem Bildschirm ändert. Das Zeigen läuft über die Verbindung der App Klassenraum. Ein Gerät der Klasse kann das Zeigen nicht starten. Die Bildschirmfotos stammen aus dem automatischen Test in virtuellen Maschinen.",
                "Only what changes on the screen is sent. Showing uses the connection of the app Classroom. A pupil device cannot start showing. The screenshots come from the automatic test in virtual machines."),
        },
    ],
}
