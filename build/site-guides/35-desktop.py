PAGE = {
    "path": "server/desktop/", "order": 35,
    "nav": ("Desktop: Taskleiste oder Dock", "Desktop: taskbar or dock"),
    "summary": (
        "Zwei Anordnungen des Desktops: die Taskleiste für das Gerät, das Dock als eigene Wahl in der Darstellung.",
        "Two desktop layouts: the taskbar for the device, the dock as a personal choice in the appearance."),
    "title": ("Desktop: Taskleiste oder Dock – Goldfish OS", "Desktop: taskbar or dock – Goldfish OS"),
    "description": (
        "Goldfish OS hat zwei Anordnungen des Desktops: die Taskleiste wie unter Windows 11 und ein Dock mit Leiste oben. Die Schule wählt sie pro Gerät, angemeldete Schüler:innen und Lehrer:innen wählen ihre eigene.",
        "Goldfish OS has two desktop layouts: the taskbar as on Windows 11 and a dock with a bar at the top. The school chooses one per device, signed-in pupils and teachers choose their own."),
    "h1": ("Jede:r findet sich <em>sofort zurecht</em>.", "Everyone feels <em>at home at once</em>."),
    "lead": (
        "Die Taskleiste ist die Voreinstellung. Das Dock ist die zweite Anordnung. Programme, Dateien und Tastenkürzel sind in beiden gleich.",
        "The taskbar is the default. The dock is the second layout. Programs, files and shortcuts are the same in both."),
    "sections": [
        {
            "id": "layouts", "eyebrow": ("Zwei Anordnungen", "Two layouts"),
            "heading": ("Taskleiste und Dock", "Taskbar and dock"),
            "cards": [
                {
                    "title": ("Taskleiste", "Taskbar (Taskleiste)"),
                    "shots": [{
                        "img": "layout-taskbar", "src": "layout-taskbar",
                        "alt": ("Der Desktop mit der Taskleiste: unten eine schwarze Leiste mit dem Startknopf aus neun Punkten links, den Apps daneben und rechts Uhr, Netzwerk, Lautstärke und Ausschalten. In der Mitte das Fenster Dateien.",
                                "The desktop with the taskbar: at the bottom a black bar with the start button of nine dots at the left, the apps next to it and at the right clock, network, volume and power. In the middle the window Dateien (Files)."),
                        "caption": ("Die Taskleiste.", "The taskbar."),
                    }],
                    "text": (
                        "<p>Unten die Taskleiste mit Startknopf, Apps und Uhr, die Fensterknöpfe rechts. Die Super-Taste öffnet das Startmenü.</p>",
                        "<p>At the bottom the taskbar with start button, apps and clock, the window buttons on the right. The Super key opens the start menu.</p>"),
                },
                {
                    "title": ("Dock", "Dock"),
                    "shots": [{
                        "img": "layout-dock", "src": "layout-dock",
                        "alt": ("Der Desktop mit dem Dock: oben eine schmale Leiste mit Datum und Uhrzeit in der Mitte, unten mittig das Dock mit dem Knopf für alle Apps, den Apps und dem Papierkorb. Leiste und Dock zeigen das Hintergrundbild verschwommen. In der Mitte das Fenster Dateien mit den Fensterknöpfen links.",
                                "The desktop with the dock: at the top a narrow bar with date and time in the middle, at the bottom centre the dock with the button for all apps, the apps and the trash. Bar and dock show the wallpaper blurred. In the middle the window Dateien (Files) with the window buttons on the left."),
                        "caption": ("Das Dock.", "The dock."),
                    }],
                    "text": (
                        "<p>Oben die Leiste von GNOME, unten das Dock. Beide zeigen das Hintergrundbild leicht verschwommen. Berührt ein Fenster die Leiste, wird sie schwarz. Die Fensterknöpfe stehen links. Die Super-Taste öffnet die Übersicht.</p>",
                        "<p>At the top GNOME's bar, at the bottom the dock. Both show the wallpaper slightly blurred. When a window touches the bar, it turns black. The window buttons are on the left. The Super key opens the overview.</p>"),
                },
            ],
            "note": (
                "<p>In beiden Anordnungen gilt: Alt+Tab wechselt zwischen den Fenstern und zeigt von jedem eine Vorschau. Es gibt genau eine Arbeitsfläche, keine virtuellen Desktops.</p>",
                "<p>In both layouts: Alt+Tab switches between the windows and shows a preview of each. There is exactly one workspace, no virtual desktops.</p>"),
        },
        {
            "id": "choose", "eyebrow": ("Für das Gerät", "For the device"),
            "heading": ("Die Anordnung des Geräts", "The device's layout"),
            "steps": [
                {
                    "id": "device", "title": ("In der Geräte-Einrichtung", "In Device setup"),
                    "text": (
                        "<p>In der <em>Geräte-Einrichtung</em> auf der Seite <em>Desktop</em> unter <em>Anordnung</em> wählen. Sie gilt ab dem nächsten Start.</p>\n<p>Mit <a href=\"{server}settings/\">Einstellungen verteilen</a> bekommen alle Geräte die Anordnung des Schulservers. In der <a href=\"{home}config/desktop/\"><code>desktop.json</code></a> heißt der Eintrag <code>layout</code>.</p>",
                        "<p>In <em>Device setup</em> choose it on the page <em>Desktop</em> under <em>Anordnung</em> (layout). It applies from the next start.</p>\n<p>With <a href=\"{server}settings/\">Distribute settings</a> all devices get the school server's layout. In <a href=\"{home}config/desktop/\"><code>desktop.json</code></a> the entry is <code>layout</code>.</p>"),
                    "shots": [{
                        "img": "device-setup-layout", "src": "device-setup-desktop-layout", "crop": "window",
                        "alt": ("Geräte-Einrichtung, Seite Desktop: die Gruppen Stil, Anordnung mit den Vorschauen Taskleiste und Dock (gewählt) und Akzentfarbe.",
                                "Device setup, page Desktop: the groups Stil (style), Anordnung with the previews Taskleiste and Dock (chosen) and Akzentfarbe (accent colour)."),
                        "caption": ("<em>Anordnung</em> in der Geräte-Einrichtung.", "<em>Layout</em> (Anordnung) in Device setup."),
                    }],
                },
            ],
        },
        {
            "id": "personal", "eyebrow": ("Für angemeldete Personen", "For signed-in people"),
            "heading": ("Die eigene Anordnung", "Your own layout"),
            "steps": [
                {
                    "id": "own", "title": ("In der Darstellung", "In the appearance"),
                    "text": (
                        "<p>Wer mit einem persönlichen Laufwerk angemeldet ist (am <a href=\"{server}accounts/\">Schulserver</a> der eigene Ordner), wählt in <em>Darstellung</em> unter <em>Anordnung</em> die eigene. Der Desktop wechselt sofort, offene Fenster bleiben offen.</p>\n<p>Die Wahl gilt an jedem Gerät nach der Anmeldung. Nach <em>Abmelden</em> gilt wieder die Anordnung des Geräts.</p>",
                        "<p>Anyone signed in with a personal drive (on the <a href=\"{server}accounts/\">school server</a> the own folder) chooses their own in <em>Darstellung</em> (appearance) under <em>Anordnung</em>. The desktop changes at once, open windows stay open.</p>\n<p>The choice applies on every device after signing in. After <em>Abmelden</em> (sign out) the device's layout applies again.</p>"),
                    "shots": [{
                        "img": "appearance-layout", "src": "look-window-layout", "crop": [650, 700, 620, 266], "narrow": True,
                        "alt": ("Das Fenster Darstellung, Gruppe Anordnung: zwei Vorschauen mit dem Hintergrundbild, links Taskleiste (gewählt), rechts Dock.",
                                "The window Darstellung, group Anordnung: two previews with the wallpaper, Taskleiste (chosen) on the left, Dock on the right."),
                        "caption": ("<em>Anordnung</em> in der Darstellung.", "<em>Layout</em> (Anordnung) in the appearance."),
                    }],
                },
            ],
        },
        {
            "id": "monitors", "eyebrow": ("Mehrere Bildschirme", "Several screens"),
            "heading": ("Mit Beamer oder zweitem Bildschirm", "With a projector or a second screen"),
            "steps": [
                {
                    "id": "two", "title": ("Taskleiste auf jedem Bildschirm", "A taskbar on every screen"),
                    "text": (
                        "<p>In der Taskleiste hat jeder Bildschirm eine eigene Taskleiste mit Startknopf und Uhr, wie unter Windows 11. Jede zeigt alle Apps.</p>\n<p>Im Dock stehen Leiste und Dock nur auf dem Hauptbildschirm.</p>",
                        "<p>In the taskbar layout every screen has its own taskbar with start button and clock, as on Windows 11. Each shows all apps.</p>\n<p>In the dock layout the bar and the dock are on the main screen only.</p>"),
                    "shots": [{
                        "img": "two-monitors", "src": "two-monitors-taskbar",
                        "alt": ("Zwei Bildschirme nebeneinander, beide mit derselben Taskleiste unten: Startknopf, Apps, Uhr.",
                                "Two screens side by side, both with the same taskbar at the bottom: start button, apps, clock."),
                        "caption": ("Zwei Bildschirme, zwei Taskleisten.", "Two screens, two taskbars."),
                    }],
                },
            ],
        },
    ],
}
