/* The configuration editor's form: fills in, opens, checks and writes the
   files of the configuration package with GoldfishCore (config-core.js).
   Shared by the editor with all files (build/config-editor.html.in, where
   build/site-docs.py inlines this file, so that the page works as one file
   on the stick) and the editor of one file on each file's documentation
   page (config-page.js). It loads nothing and sends nothing.

     var editor = GoldfishEditor.create({
       host: element,          the sections of the files go here
       reportHost: element,    the report of opened files (optional)
       topics: ["apps"],       the files shown (default: all)
       lang: "en" or "de",
       heading: "h2", "h3" or false (the heading of a file's section),
       onChange: function      called after every change (optional)
     });
*/
var GoldfishEditor = (function () {
  "use strict";
  var C = GoldfishCore;

  var T = {
    en: {
      title: "Configuration editor",
      privacyHead: "Nothing leaves your browser.",
      privacy: "This page works without the internet. It loads nothing and sends nothing: the files you open or fill in here stay on this computer, and only you save them, with the download buttons.",
      intro: "Fill in the files you need, or open existing ones to change them. A section you do not touch produces no file; without a file the default applies. Every file is checked with the same rules as the installer.",
      open: "Open files…", fresh: "Start fresh", zipAll: "Download all (ZIP)",
      dropHint: "Or drop the files (or a ZIP of them) anywhere on this page.",
      dropNow: "Drop the files to open them.",
      footer: "Copy the downloaded files to the top level of the stick's drive GOLDFISH, next to inventory.csv (unpack the ZIP first). The installer checks them again before it erases anything.",
      docs: "Every key is described on",
      confirmFresh: "Forget every file filled in on this page?",
      noFiles: "No file filled in yet.",
      zipFiles: "The ZIP holds: ", zipBlocked: "Fix the problems first: ",
      written: "This file is written.", notWritten: "No file. Without it: ",
      download: "Download ", removeFile: "Leave this file out",
      showFile: "Show the file", noProblems: "No problems found.",
      fixFirst: "Fix the problems to download the file.",
      reportHead: "Opened files",
      loaded: "opened", loadedProblems: "opened, with problems (shown in its section):",
      notLoaded: "not opened:", unknownFile: "not a file of the package; ignored.",
      picture: "a picture is not opened here; copy it next to desktop.json on the stick yourself.",
      zipBad: "not a ZIP this page can read; unpack it and open the files.",
      zipEntryBad: "this ZIP entry is encrypted or compressed in a way this browser cannot read.",
      replacedBy: "opened twice; the later file counts.",
      wrongPart: "This part of the file has the wrong form and cannot be shown here.",
      replacePart: "Replace it with an empty entry",
      remove: "Remove",
      // device
      deviceNote: "For one device only: a stick with device.json installs every device under the same name.",
      room: "Room", roomHint: "Letters a–z and digits, for example r204. The device is named <room>-<number>.",
      updates: "Update channel", updatesHint: "stable, testing or a fixed version such as 2026.12.20.1. Empty: the stick's channel, stable or, on the stick of a pre-release, testing. A device paired with a school server follows the server's channel.",
      number: "Number", numberHint: "Letters a–z and digits, for example 07.",
      // network
      useWifi: "Connect to a Wi-Fi network", ssid: "Network name (SSID)", ssidHint: "At most 32 bytes.",
      hidden: "Hidden network (does not show its name)",
      noWifiNote: "Without a Wi-Fi network: network cable only.",
      wifiNote: "With the Wi-Fi password this file holds a password: keep the stick in a safe place.",
      // admin
      adminNote: "This file holds the admin password: keep the stick in a safe place. Without admin.json the installer asks on every device.",
      admin: "Admin password", adminHint: "Also the password of the boot menu. \"change-me\" is refused.",
      wifiPass: "Wi-Fi password", wifiPassHint: "8 to 63 characters. Empty: the installer asks on every device.",
      openWifi: "Open network without password",
      showPasswords: "Show passwords",
      // apps
      appsModeChange: "Keep the default list and change it", appsModeReplace: "Write the whole list yourself",
      add: "Add", addHint: "One Flatpak app ID per line (for example org.gnome.Calculator), or an https:// address of a .flatpakref file.",
      removeApps: "Remove", removeHint: "One app ID per line.",
      apps: "The complete list", appsHint: "One app ID or .flatpakref address per line; the devices install exactly these apps.",
      // desktop
      bookmarks: "Firefox bookmarks", bookmark: "Bookmark", bmTitle: "Title", bmUrl: "Address",
      bmUrlHint: "http:// or https://", addBookmark: "Add bookmark",
      wallpaper: "Wallpaper", wallpaperHint: "File name of a JPEG or PNG picture (at most 20 MB). Copy the picture next to desktop.json on the stick.",
      pointer: "Pointer speed", touchpad: "Touchpad", mouse: "Mouse",
      speedHint: "From -1.0 (slow) to 1.0 (fast); empty: the default.",
      layout: "Layout", layoutTaskbar: "Taskbar", layoutDock: "Dock",
      appearance: "Appearance of the shared account", style: "Style", accent: "Accent colour",
      selection: "Wallpaper of the selection", systemDefault: "Default",
      selectionHint: "A wallpaper file above wins.",
      // rooms
      roomsNote: "The installer shows these rooms above the room question; the room is typed, and any other name is accepted as another room. A device gets the printers of its room; the first one is its default printer.",
      printers: "Printers", printer: "Printer", pName: "Name", pNameHint: "Letters, digits, - _ . (no spaces)",
      pUri: "Address", pUriHint: "The printer's fixed IP address (for example 192.168.10.25) or, without one, its Bonjour name from its network status page (for example hp-lehrerzimmer; only in the same network segment). A complete ipp:// or ipps:// address is taken as it is.", pUriResult: "Written to the file as: ",
      pDesc: "Description", pLoc: "Location", addPrinter: "Add printer",
      roomsList: "Rooms", roomItem: "Room", roomName: "Name", roomNameHint: "Letters a–z and digits, for example r204",
      roomPrinters: "Printers of this room", noPrinters: "No printers yet: add them above.",
      firstDefault: "Default printer: ", keeps: "Also kept from the file: ", addRoom: "Add room",
      undefinedPrinter: " (not in the list of printers)",
      defaults: "Printers of any other room", defaultsHint: "For a device whose room is not in the list.",
      // netdrives
      netNote: "The sign-in window \"My files\" connects these network drives with the user name and password a student types.",
      service: "Service", sName: "Name", sNameHint: "Shown in the sign-in window, for example School server",
      domain: "Domain", domainHint: "Optional: the Windows domain of the sign-in.",
      drives: "Drives", drive: "Drive", dName: "Name", dNameHint: "Shown in Files. {user} stands for the user name typed in.", dUrl: "Address",
      dUrlHint: "smb://, dav:// or davs://; {user} stands for the user name typed in. A share name ending in $ is a hidden Windows share: smb://server/{user}$ becomes smb://server/anna.muster$ for anna.muster.",
      addDrive: "Add drive", addService: "Add service",
      personal: "Personal drive: keeps the person's appearance (file .goldfish.json)",
      // classroom
      teacherPc: "Teacher PC of the room",
      teacherPcHint: "The app Classroom (Klassenraum) of a teacher PC locks and views the devices of its room without a password; on any other device it asks for the admin password.",
      loginScreen: "Show the login screen at the start",
      loginScreenHint: "Instead of signing the shared account in automatically. A click on its name signs in without a password; other accounts (admin, accounts a school added) ask for theirs.",
      dailyRestart: "Restart for a new day", dailySchool: "As the school says (desktop.json, off without it)", dailyOn: "On", dailyOff: "Off",
      accountName: "Name of the shared account", accountNameHint: "Shown on the login screen, for example School or Library. Empty: Guest, in the language of the system.",
      schoolDaily: "Restart devices for a new day",
      onlyReleased: "Only released printers",
      onlyReleasedHint: "Only the printers of this file are used, also while it lists none. Without a printer and without this, every printer in the network appears.",
      keepFiles: "Keep files after signing out", keepFilesSchool: "Keep files after signing out on all devices",
      keepFilesHint: "Files saved only on the device, for a few days. Without browser data and hidden files. In the account admin they are in the folder Kept files.",
      keep_session_mb: "Megabytes per session", keep_session_mbHint: "If it is more, nothing of this session is kept. Without a value: 500.",
      keep_days: "Days", keep_daysHint: "Then they are deleted. Without a value: 14.",
      keep_disk_percent: "Percent of the disk", keep_disk_percentHint: "For all sessions together; the oldest goes first. Without a value: 10.",
      dailyRestartHint: "A device that was used and stayed on or asleep over night restarts as soon as nobody uses it. Files saved only on the device are gone then.",
      classroomNote: "The school key lets the app Classroom (Klassenraum) view, control, lock and switch the devices of a room. Generate it once and put the same classroom.json on every stick of the school. It holds a secret key: keep the stick in a safe place.",
      generateKey: "Generate key", replaceKey: "Replace the school key? Devices installed with the old key cannot be reached with the new one until they read it from a stick.",
      noGenerator: "This browser cannot generate the key (it needs Ed25519 in the Web Crypto API: a current Firefox, Chrome, Edge or Safari).",
      // server
      pairingKey: "Pairing key", pairingKeyHint: "32 random bytes in base64, from \u201cGenerate key\u201d or from openssl rand -base64 32.",
      replacePairingKey: "Replace the pairing key? Devices with the old key pair only after they read the new one from a stick.",
      serverName: "School server: device name", serverNameHint: "For example r12-01. That device takes the role by itself.",
      schoolKey: "School key", schoolKeyHint: "An Ed25519 key in OpenSSH's format without a passphrase, from \u201cGenerate key\u201d or from ssh-keygen -t ed25519 -N \"\".",
      fingerprint: "Fingerprint (shown in Device setup): ",
      // the editor on a file's documentation page
      openOne: "Open your file…", dropHintOne: "Or drop the file anywhere on this page.",
      editExample: "Edit this example in the form", editDefault: "Edit this list in the form",
      example: "the example of this page", defaultList: "the default list of this page",
      otherFile: "a file for another page; open it on its own page or in the editor with all files."
    },
    de: {
      title: "Konfigurations-Editor",
      privacyHead: "Nichts verlässt den Browser.",
      privacy: "Diese Seite funktioniert ohne Internet. Sie lädt nichts nach und sendet nichts: Die Dateien, die hier geöffnet oder ausgefüllt werden, bleiben auf diesem Computer und werden nur über die Download-Knöpfe gespeichert.",
      intro: "Die benötigten Dateien ausfüllen oder vorhandene öffnen und ändern. Ein Abschnitt, der nicht angefasst wird, ergibt keine Datei; ohne Datei gilt die Voreinstellung. Jede Datei wird mit denselben Regeln geprüft wie im Installer.",
      open: "Dateien öffnen…", fresh: "Neu beginnen", zipAll: "Alle herunterladen (ZIP)",
      dropHint: "Oder die Dateien (oder ein ZIP davon) irgendwo auf diese Seite ziehen.",
      dropNow: "Dateien hier loslassen, um sie zu öffnen.",
      footer: "Die heruntergeladenen Dateien auf die oberste Ebene des Laufwerks GOLDFISH des Sticks kopieren, neben inventory.csv (das ZIP vorher entpacken). Der Installer prüft sie noch einmal, bevor er etwas löscht.",
      docs: "Alle Schlüssel sind beschrieben auf",
      confirmFresh: "Alle auf dieser Seite ausgefüllten Dateien verwerfen?",
      noFiles: "Noch keine Datei ausgefüllt.",
      zipFiles: "Das ZIP enthält: ", zipBlocked: "Erst die Fehler beheben: ",
      written: "Diese Datei wird geschrieben.", notWritten: "Keine Datei. Ohne sie: ",
      download: "Herunterladen: ", removeFile: "Diese Datei weglassen",
      showFile: "Datei anzeigen", noProblems: "Keine Fehler gefunden.",
      fixFirst: "Erst die Fehler beheben, dann herunterladen.",
      reportHead: "Geöffnete Dateien",
      loaded: "geöffnet", loadedProblems: "geöffnet, mit Fehlern (im Abschnitt angezeigt):",
      notLoaded: "nicht geöffnet:", unknownFile: "keine Datei des Pakets; ignoriert.",
      picture: "Bilder werden hier nicht geöffnet; das Bild selbst neben desktop.json auf den Stick kopieren.",
      zipBad: "kein ZIP, das diese Seite lesen kann; bitte entpacken und die Dateien öffnen.",
      zipEntryBad: "dieser Eintrag des ZIP ist verschlüsselt oder so komprimiert, dass dieser Browser ihn nicht lesen kann.",
      replacedBy: "doppelt geöffnet; die spätere Datei gilt.",
      wrongPart: "Dieser Teil der Datei hat die falsche Form und kann hier nicht angezeigt werden.",
      replacePart: "Durch einen leeren Eintrag ersetzen",
      remove: "Entfernen",
      deviceNote: "Nur für ein einzelnes Gerät: Ein Stick mit device.json installiert jedes Gerät unter demselben Namen.",
      room: "Raum", roomHint: "Buchstaben a–z und Ziffern, zum Beispiel r204. Das Gerät heißt <Raum>-<Nummer>.",
      updates: "Update-Kanal", updatesHint: "stable (Stabil), testing (Test) oder eine feste Version wie 2026.12.20.1. Leer: der Kanal des Sticks, stable oder beim Stick einer Vorabversion testing. Ein mit dem Schulserver verbundenes Gerät folgt dem Kanal des Servers.",
      number: "Nummer", numberHint: "Buchstaben a–z und Ziffern, zum Beispiel 07.",
      useWifi: "Mit einem WLAN verbinden", ssid: "Netzname (SSID)", ssidHint: "Höchstens 32 Byte.",
      hidden: "Verstecktes Netz (zeigt seinen Namen nicht)",
      noWifiNote: "Ohne WLAN: nur Netzwerkkabel.",
      wifiNote: "Mit dem WLAN-Passwort enthält diese Datei ein Passwort: den Stick sicher aufbewahren.",
      adminNote: "Diese Datei enthält das Admin-Passwort: den Stick sicher aufbewahren. Ohne admin.json fragt der Installer auf jedem Gerät.",
      admin: "Admin-Passwort", adminHint: "Auch das Passwort des Bootmenüs. \"change-me\" wird abgelehnt.",
      wifiPass: "WLAN-Passwort", wifiPassHint: "8 bis 63 Zeichen. Leer: Der Installer fragt auf jedem Gerät.",
      openWifi: "Offenes Netz ohne Passwort",
      showPasswords: "Passwörter anzeigen",
      appsModeChange: "Standardliste behalten und ändern", appsModeReplace: "Die ganze Liste selbst schreiben",
      add: "Hinzufügen", addHint: "Eine Flatpak-App-ID pro Zeile (zum Beispiel org.gnome.Calculator) oder eine https://-Adresse einer .flatpakref-Datei.",
      removeApps: "Entfernen", removeHint: "Eine App-ID pro Zeile.",
      apps: "Die vollständige Liste", appsHint: "Eine App-ID oder .flatpakref-Adresse pro Zeile; die Geräte installieren genau diese Apps.",
      bookmarks: "Firefox-Lesezeichen", bookmark: "Lesezeichen", bmTitle: "Titel", bmUrl: "Adresse",
      bmUrlHint: "http:// oder https://", addBookmark: "Lesezeichen hinzufügen",
      wallpaper: "Hintergrundbild", wallpaperHint: "Dateiname eines JPEG- oder PNG-Bildes (höchstens 20 MB). Das Bild neben desktop.json auf den Stick kopieren.",
      pointer: "Zeigergeschwindigkeit", touchpad: "Touchpad", mouse: "Maus",
      speedHint: "Von -1,0 (langsam) bis 1,0 (schnell); leer: die Voreinstellung.",
      layout: "Anordnung", layoutTaskbar: "Taskleiste", layoutDock: "Dock",
      appearance: "Darstellung des gemeinsamen Kontos", style: "Stil", accent: "Akzentfarbe",
      selection: "Hintergrundbild der Auswahl", systemDefault: "Standard",
      selectionHint: "Eine Bilddatei oben hat Vorrang.",
      roomsNote: "Der Installer zeigt diese Räume über der Frage nach dem Raum an; der Raum wird eingetippt, jeder andere Name gilt als anderer Raum. Ein Gerät bekommt die Drucker seines Raums; der erste ist sein Standarddrucker.",
      printers: "Drucker", printer: "Drucker", pName: "Name", pNameHint: "Buchstaben, Ziffern, - _ . (keine Leerzeichen)",
      pUri: "Adresse", pUriHint: "Die feste IP-Adresse des Druckers (zum Beispiel 192.168.10.25) oder, ohne feste Adresse, sein Bonjour-Name von seiner Netzwerk-Statusseite (zum Beispiel hp-lehrerzimmer; nur im selben Netzwerksegment). Eine vollständige ipp://- oder ipps://-Adresse wird so übernommen.", pUriResult: "In der Datei steht dann: ",
      pDesc: "Beschreibung", pLoc: "Standort", addPrinter: "Drucker hinzufügen",
      roomsList: "Räume", roomItem: "Raum", roomName: "Name", roomNameHint: "Buchstaben a–z und Ziffern, zum Beispiel r204",
      roomPrinters: "Drucker dieses Raums", noPrinters: "Noch keine Drucker: oben hinzufügen.",
      firstDefault: "Standarddrucker: ", keeps: "Aus der Datei übernommen: ", addRoom: "Raum hinzufügen",
      undefinedPrinter: " (nicht in der Liste der Drucker)",
      defaults: "Drucker aller anderen Räume", defaultsHint: "Für ein Gerät, dessen Raum nicht in der Liste steht.",
      netNote: "Das Anmeldefenster „Meine Dateien“ verbindet diese Netzlaufwerke mit dem Benutzernamen und Passwort, die die Person eingibt, Schüler:in oder Lehrer:in.",
      service: "Dienst", sName: "Name", sNameHint: "Steht im Anmeldefenster, zum Beispiel Schulserver",
      domain: "Domäne", domainHint: "Optional: die Windows-Domäne der Anmeldung.",
      drives: "Laufwerke", drive: "Laufwerk", dName: "Name", dNameHint: "So heißt das Laufwerk in Dateien. {user} steht für den eingegebenen Benutzernamen.", dUrl: "Adresse",
      dUrlHint: "smb://, dav:// oder davs://; {user} steht für den eingegebenen Benutzernamen. Ein Freigabename mit $ am Ende ist eine versteckte Windows-Freigabe: Aus smb://server/{user}$ wird für anna.muster smb://server/anna.muster$.",
      addDrive: "Laufwerk hinzufügen", addService: "Dienst hinzufügen",
      personal: "Persönliches Laufwerk: speichert die Darstellung der Person (Datei .goldfish.json)",
      teacherPc: "Lehrerrechner des Raums",
      teacherPcHint: "Die App Klassenraum eines Lehrerrechners sperrt und zeigt die Geräte ihres Raums ohne Passwort; auf jedem anderen Gerät fragt sie nach dem Admin-Passwort.",
      loginScreen: "Beim Start den Anmeldebildschirm zeigen",
      loginScreenHint: "Statt das gemeinsame Konto automatisch anzumelden. Ein Klick auf seinen Namen meldet ohne Passwort an; andere Konten (admin, von der Schule angelegte Konten) fragen nach ihrem Passwort.",
      dailyRestart: "Für einen neuen Tag neu starten", dailySchool: "Wie die Schule vorgibt (desktop.json, sonst aus)", dailyOn: "Ein", dailyOff: "Aus",
      accountName: "Name des gemeinsamen Kontos", accountNameHint: "Steht auf dem Anmeldebildschirm, zum Beispiel Schule oder Bibliothek. Leer: Gast, in der Sprache des Systems.",
      schoolDaily: "Geräte für einen neuen Tag neu starten",
      onlyReleased: "Nur freigegebene Drucker",
      onlyReleasedHint: "Nur die Drucker dieser Datei gelten, auch wenn sie noch keinen nennt. Ohne Drucker und ohne diese Einstellung erscheint jeder Drucker im Netz.",
      keepFiles: "Dateien nach dem Abmelden aufheben", keepFilesSchool: "Dateien nach dem Abmelden auf allen Geräten aufheben",
      keepFilesHint: "Nur auf dem Gerät gespeicherte Dateien, für ein paar Tage. Ohne Browserdaten und versteckte Dateien. Im Konto admin liegen sie im Ordner „Aufgehobene Dateien“.",
      keep_session_mb: "Megabyte je Sitzung", keep_session_mbHint: "Ist es mehr, wird von dieser Sitzung nichts aufgehoben. Ohne Angabe: 500.",
      keep_days: "Tage", keep_daysHint: "Danach werden sie gelöscht. Ohne Angabe: 14.",
      keep_disk_percent: "Prozent der Festplatte", keep_disk_percentHint: "Für alle Sitzungen zusammen, die älteste fällt zuerst weg. Ohne Angabe: 10.",
      dailyRestartHint: "Blieb ein Gerät nach der Benutzung über Nacht an oder im Ruhezustand, startet es neu, sobald es niemand benutzt. Nur auf dem Gerät gespeicherte Dateien sind dann weg.",
      classroomNote: "Mit dem Schulschlüssel zeigt, steuert, sperrt und schaltet die App Klassenraum die Geräte eines Raums. Einmal erzeugen und dieselbe classroom.json auf jeden Stick der Schule legen. Sie enthält einen geheimen Schlüssel: den Stick sicher aufbewahren.",
      generateKey: "Schlüssel erzeugen", replaceKey: "Den Schulschlüssel ersetzen? Geräte mit dem alten Schlüssel sind mit dem neuen erst erreichbar, wenn sie ihn vom Stick eingelesen haben.",
      noGenerator: "Dieser Browser kann den Schlüssel nicht erzeugen (dafür braucht er Ed25519 in der Web-Crypto-API: ein aktueller Firefox, Chrome, Edge oder Safari).",
      pairingKey: "Verbindungsschlüssel", pairingKeyHint: "32 Zufallsbytes in Base64, von \u201eSchlüssel erzeugen\u201c oder von openssl rand -base64 32.",
      replacePairingKey: "Den Verbindungsschlüssel ersetzen? Geräte mit dem alten Schlüssel verbinden sich erst, wenn sie den neuen vom Stick eingelesen haben.",
      serverName: "Schulserver: Gerätename", serverNameHint: "Zum Beispiel r12-01. Dieses Gerät übernimmt die Rolle von selbst.",
      schoolKey: "Schulschlüssel", schoolKeyHint: "Ein Ed25519-Schlüssel im Format von OpenSSH ohne Passphrase, von \u201eSchlüssel erzeugen\u201c oder von ssh-keygen -t ed25519 -N \"\".",
      fingerprint: "Fingerabdruck (steht in der Geräte-Einrichtung): ",
      openOne: "Eigene Datei öffnen…", dropHintOne: "Oder die Datei irgendwo auf diese Seite ziehen.",
      editExample: "Dieses Beispiel im Formular bearbeiten", editDefault: "Diese Liste im Formular bearbeiten",
      example: "das Beispiel dieser Seite", defaultList: "die Standardliste dieser Seite",
      otherFile: "eine Datei für eine andere Seite; auf ihrer eigenen Seite oder im Editor mit allen Dateien öffnen."
    }
  };

  var TOPIC_TEXT = {
    en: {
      device: ["Room and number of one device", "the installer asks for room and number on every device."],
      network: ["Wi-Fi network and its password", "network cable only."],
      admin: ["Admin password", "the installer asks for the admin password on every device."],
      apps: ["Apps added, removed or replaced", "the default app list."],
      desktop: ["Bookmarks, wallpaper, pointer speeds, layout, appearance", "no bookmarks, the system's wallpaper and pointer speeds, the taskbar, a light style with blue."],
      rooms: ["Rooms and their printers", "the room is typed in; printers are found in the network automatically."],
      netdrives: ["Network drives for \u201cMy files\u201d", "no network drives, no sign-in window."],
      classroom: ["School key of the classroom management", "no classroom management."],
      server: ["Pairing key of the school server", "devices pair with the school server only in Device setup."]
    },
    de: {
      device: ["Raum und Nummer eines Geräts", "Der Installer fragt auf jedem Gerät nach Raum und Nummer."],
      network: ["WLAN und sein Passwort", "nur Netzwerkkabel."],
      admin: ["Admin-Passwort", "Der Installer fragt auf jedem Gerät nach dem Admin-Passwort."],
      apps: ["Apps hinzufügen, entfernen oder ersetzen", "die Standardliste der Apps."],
      desktop: ["Lesezeichen, Hintergrundbild, Zeigergeschwindigkeit, Anordnung, Darstellung", "keine Lesezeichen, Hintergrundbild und Zeigergeschwindigkeit des Systems, die Taskleiste, der helle Stil mit Blau."],
      rooms: ["Räume und ihre Drucker", "Der Raum wird eingetippt; Drucker werden im Netz automatisch gefunden."],
      netdrives: ["Netzlaufwerke für \u201eMeine Dateien\u201c", "keine Netzlaufwerke, kein Anmeldefenster."],
      classroom: ["Schulschlüssel der Klassenraum-Verwaltung", "keine Klassenraum-Verwaltung."],
      server: ["Verbindungsschlüssel des Schulservers", "Geräte verbinden sich nur in der Geräte-Einrichtung mit dem Schulserver."]
    }
  };

  // The wallpapers of the selection in the image: [id, English, German].
  // Written by build/site-docs.py from config/WALLPAPER-CREDITS.md.
  var WALLPAPERS = [["beach", "Beach", "Strand"], ["mountains-sunset", "Mountains at sunset", "Berge im Abendlicht"], ["elephant", "Elephant", "Elefant"], ["kitten", "Kitten", "Kätzchen"], ["mountains-stars", "Starry sky", "Sternenhimmel"], ["flowers", "Flowers", "Blumen"], ["jellyfish", "Jellyfish", "Quallen"]];
  var STYLE_NAMES = { light: ["Light", "Hell"], dark: ["Dark", "Dunkel"] };
  var ACCENT_NAMES = { blue: ["Blue", "Blau"], teal: ["Teal", "Türkis"], green: ["Green", "Grün"], yellow: ["Yellow", "Gelb"],
    orange: ["Orange", "Orange"], red: ["Red", "Rot"], pink: ["Pink", "Rosa"], purple: ["Purple", "Lila"], slate: ["Slate", "Schiefer"] };

  var ORDER = {
    network: ["version", "wifi"], wifi: ["ssid", "password", "hidden"],
    admin: ["version", "password"],
    device: ["version", "room", "number", "role", "login", "daily_restart", "keep_files", "updates"], classroom: ["version", "private_key"],
    server: ["version", "key", "server"],
    apps: ["version", "apps", "add", "remove"],
    desktop: ["version", "bookmarks", "wallpaper", "pointer", "layout", "appearance", "daily_restart", "keep_files", "account_name"], pointer: ["touchpad_speed", "mouse_speed"],
    appearance: ["style", "accent", "wallpaper"], keep_files: ["keep", "session_mb", "days", "disk_percent"],
    rooms: ["version", "rooms", "printers", "default_printers", "only_released_printers"], room: ["name", "printers"],
    service: ["name", "domain", "drives"], drive: ["name", "url", "personal"], netdrives: ["version", "services"]
  };

  function el(tag, opts) {
    var e = document.createElement(tag);
    Object.keys(opts || {}).forEach(function (k) {
      var v = opts[k];
      if (k === "text") e.textContent = v;
      else if (k === "cls") e.className = v;
      else if (k === "on") Object.keys(v).forEach(function (ev) { e.addEventListener(ev, v[ev]); });
      else if (k === "kids") v.forEach(function (c) { if (c) e.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
      else if (k === "value" || k === "checked" || k === "disabled") e[k] = v;
      else e.setAttribute(k, v);
    });
    return e;
  }
  // Saves BYTES as a download named NAME.
  function save(name, bytes, type) {
    var url = URL.createObjectURL(new Blob([bytes], { type: type }));
    var a = el("a", { href: url, download: name });
    a.hidden = true;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 60000);
  }

  function inflate(data) {
    if (typeof DecompressionStream === "undefined") return Promise.reject(new Error("no inflate"));
    var stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
    return new Response(stream).arrayBuffer().then(function (b) { return new Uint8Array(b); });
  }

  // [{name, bytes}] or [{name, error}] of the dropped or chosen files.
  function expand(files) {
    return Promise.all(Array.from(files).map(function (file) {
      return file.arrayBuffer().then(function (buffer) {
        var bytes = new Uint8Array(buffer);
        if (!/\.zip$/i.test(file.name)) return [{ name: file.name, bytes: bytes }];
        var entries;
        try { entries = C.unzipEntries(bytes); } catch (e) { return [{ name: file.name, error: "zipBad" }]; }
        return Promise.all(entries.map(function (entry) {
          var name = file.name + ": " + entry.name;
          if (entry.method === 0) return { name: name, bytes: entry.data };
          if (entry.method !== 8) return { name: name, error: "zipEntryBad" };
          return inflate(entry.data).then(function (b) { return { name: name, bytes: b }; },
            function () { return { name: name, error: "zipEntryBad" }; });
        }));
      });
    })).then(function (groups) { return [].concat.apply([], groups); });
  }

  // Shows OVERLAY while files are dragged over the page and hands dropped
  // files to ONFILES.
  function dropTarget(overlay, onFiles) {
    var depth = 0;
    function hasFiles(e) { return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types, "Files") >= 0; }
    document.addEventListener("dragenter", function (e) { if (!hasFiles(e)) return; e.preventDefault(); depth++; overlay.hidden = false; });
    document.addEventListener("dragover", function (e) { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; });
    document.addEventListener("dragleave", function (e) { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) overlay.hidden = true; });
    document.addEventListener("drop", function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth = 0;
      overlay.hidden = true;
      onFiles(e.dataTransfer.files);
    });
  }

  function create(opts) {
    var topics = opts.topics || C.TOPICS;
    var lang = opts.lang || "en";
    var state = {};   // topic -> data that is written, or null
    var views = {};   // topic -> data the form shows (becomes state on the first change)
    var report = [];  // [{name, status, problems}]
    var showPasswords = false;
    var sectionOf = {};
    var prefix = "ge" + (++instances) + "-", ids = 0;

    function t(key) { return T[lang][key]; }
    function german() { return lang === "de"; }

    function field(label, input, hint) {
      var id = prefix + "f" + (++ids);
      input.id = id;
      var help = hint ? el("span", { cls: "hint", id: id + "-hint", text: hint }) : null;
      if (help) input.setAttribute("aria-describedby", help.id);
      return el("div", { cls: "field", kids: [el("label", { cls: "label", "for": id, text: label }), input, help] });
    }
    function check(label, checked, onChange, disabled) {
      var box = el("input", { type: "checkbox", checked: !!checked, disabled: !!disabled, on: { change: function () { onChange(box.checked); } } });
      return el("label", { cls: "check", kids: [box, el("span", { text: label })] });
    }
    function button(label, onClick, cls) { return el("button", { type: "button", cls: cls || "small", text: label, on: { click: onClick } }); }
    function shown(v) {
      if (typeof v === "string") return v;
      if (v === undefined) return "";
      if (v instanceof C.PyFloat || typeof v === "number") return C.dumps(v).trim();
      return C.dumps(v).trim();
    }

    // A text input bound to KEY of the object OBJ.
    function text(topic, obj, key, opts) {
      opts = opts || {};
      var input = el("input", {
        type: opts.password && !showPasswords ? "password" : "text", value: shown(obj.get(key)),
        autocomplete: "off", spellcheck: "false", autocapitalize: "off"
      });
      if (opts.inputmode) input.setAttribute("inputmode", opts.inputmode);
      if (opts.disabled) input.disabled = true;
      input.addEventListener("input", function () {
        var value = opts.parse ? opts.parse(input.value) : input.value;
        if (value === undefined || (opts.emptyDeletes && value === "")) obj.delete(key);
        else C.put(obj, key, value, opts.order);
        if (opts.after) opts.after(input.value);
        changed(topic);
      });
      if (opts.onchange) input.addEventListener("change", opts.onchange);
      return input;
    }

    // The printer address: typed as a host name, an IP address or a complete
    // address (C.printerUri); the file gets the complete address, shown below.
    function uriField(topic, p, order) {
      var result = el("span", { cls: "result", "aria-live": "polite" });
      function show() {
        var uri = p.get("uri");
        result.textContent = "";
        if (typeof uri === "string" && uri.trim()) result.append(t("pUriResult"), el("code", { text: uri }));
      }
      var input = text(topic, p, "uri", { order: order, parse: C.printerUri, after: show });
      var box = field(t("pUri"), input, t("pUriHint"));
      result.id = input.id + "-result";
      input.setAttribute("aria-describedby", input.id + "-result " + input.id + "-hint");
      box.classList.add("wide");
      box.insertBefore(result, box.lastChild);
      show();
      return box;
    }

    function changed(topic) {
      if (!state[topic]) state[topic] = views[topic];
      refresh(topic);
    }
    function restructure(topic) { changed(topic); render(topic); }

    function wrongPart(topic, fix) {
      return el("div", { cls: "wrongpart", kids: [el("p", { text: t("wrongPart") }),
        button(t("replacePart"), function () { fix(); restructure(topic); })] });
    }
    function isMap(v) { return v instanceof Map; }
    function list(obj, key, order) {
      if (!Array.isArray(obj.get(key))) C.put(obj, key, [], order);
      return obj.get(key);
    }
    function item(title, onRemove, kids) {
      return el("div", { cls: "item", kids: [el("div", { cls: "item-head", kids: [el("b", { text: title }), button(t("remove"), onRemove)] })].concat(kids) });
    }

    // --- The forms ------------------------------------------------------------------

    var FORMS = {};

    // The device's own value; "school", the default, leaves the key out.
    function dailyRestart(topic, m) {
      var options = [["school", t("dailySchool")], ["on", t("dailyOn")], ["off", t("dailyOff")]], current = m.get("daily_restart");
      if (typeof current === "string" && !options.some(function (o) { return o[0] === current; })) options.push([current, current]);
      var select = el("select", { kids: options.map(function (o) { return el("option", { value: o[0], text: o[1] }); }) });
      select.value = typeof current === "string" ? current : "school";
      select.addEventListener("change", function () {
        if (select.value === "school") m.delete("daily_restart");
        else C.put(m, "daily_restart", select.value, ORDER.device);
        changed(topic);
      });
      return select;
    }

    // Keeping files of the shared account, with its limits while it is on.
    // "school", the device's default, leaves the key out.
    function keepFiles(topic, m, school) {
      var keep = m.get("keep_files");
      if (m.has("keep_files") && !isMap(keep)) return wrongPart(topic, function () { m.delete("keep_files"); });
      var current = isMap(keep) ? keep.get("keep") : undefined, parts = [];
      function choose(value) {
        if (value === "school") m.delete("keep_files");
        else {
          if (!isMap(keep)) C.put(m, "keep_files", keep = new Map(), ORDER[topic]);
          C.put(keep, "keep", value, ORDER.keep_files);
        }
        restructure(topic);
      }
      if (school) parts.push(check(t("keepFilesSchool"), current === "on", function (on) { choose(on ? "on" : "off"); }),
        el("p", { cls: "ge-note", text: t("keepFilesHint") }));
      else {
        var options = [["school", t("dailySchool")], ["on", t("dailyOn")], ["off", t("dailyOff")]];
        if (typeof current === "string" && !options.some(function (o) { return o[0] === current; })) options.push([current, current]);
        var select = el("select", { kids: options.map(function (o) { return el("option", { value: o[0], text: o[1] }); }) });
        select.value = typeof current === "string" ? current : "school";
        select.addEventListener("change", function () { choose(select.value); });
        parts.push(field(t("keepFiles"), select, t("keepFilesHint")));
      }
      if (current === "on") {
        parts.push(el("div", { cls: "grid", kids: ORDER.keep_files.slice(1).map(function (key) {
          return field(t("keep_" + key), text(topic, keep, key, { order: ORDER.keep_files, inputmode: "numeric", emptyDeletes: true,
            parse: function (value) { return /^\s*\d{1,9}\s*$/.test(value) ? Number(value) : value; } }), t("keep_" + key + "Hint"));
        }) }));
      }
      return el("div", { kids: parts });
    }

    FORMS.device = function (topic, m) {
      return [el("p", { cls: "ge-note", text: t("deviceNote") }),
        el("div", { cls: "grid", kids: [
          field(t("room"), text(topic, m, "room"), t("roomHint")),
          field(t("number"), text(topic, m, "number"), t("numberHint"))] }),
        check(t("teacherPc"), m.get("role") === "teacher", function (on) {
          // "pupil" stays written if the file had a role: the stick then sets it.
          if (on) C.put(m, "role", "teacher", ORDER.device);
          else if (m.has("role")) m.set("role", "pupil");
          changed(topic);
        }),
        el("p", { cls: "ge-note", text: t("teacherPcHint") }),
        check(t("loginScreen"), m.get("login") === "screen", function (on) {
          // "automatic" stays written if the file had it: the stick then sets it.
          if (on) C.put(m, "login", "screen", ORDER.device);
          else if (m.has("login")) m.set("login", "automatic");
          changed(topic);
        }),
        el("p", { cls: "ge-note", text: t("loginScreenHint") }),
        field(t("dailyRestart"), dailyRestart(topic, m), t("dailyRestartHint")),
        keepFiles(topic, m, false),
        field(t("updates"), text(topic, m, "updates", { emptyDeletes: true, order: ORDER.device }), t("updatesHint"))];
    };

    FORMS.classroom = function (topic, m) {
      var area = el("textarea", { rows: "9", spellcheck: "false", autocapitalize: "off",
        value: shown(m.get("private_key")) });
      var print = el("p", { cls: "ge-note" });
      function showPrint() {
        var key = m.get("private_key");
        print.textContent = "";
        if (typeof key !== "string" || !window.crypto || !window.crypto.subtle) return;
        C.schoolKeyFingerprint(window.crypto, key).then(function (value) {
          if (value && m.get("private_key") === key) print.textContent = t("fingerprint") + value;
        });
      }
      area.addEventListener("input", function () {
        C.put(m, "private_key", area.value.trim() ? area.value.trim() + "\n" : area.value, ORDER.classroom);
        changed(topic);
        showPrint();
      });
      var failed = el("p", { cls: "ge-note", hidden: "" });
      var make = button(t("generateKey"), function () {
        if (typeof m.get("private_key") === "string" && m.get("private_key").trim() &&
            !window.confirm(t("replaceKey"))) return;
        C.generateSchoolKey(window.crypto).then(function (key) {
          C.put(m, "private_key", key, ORDER.classroom);
          restructure(topic);
        }, function () {
          failed.textContent = t("noGenerator");
          failed.hidden = false;
        });
      });
      if (!window.crypto || !window.crypto.subtle) make.disabled = true;
      showPrint();
      return [el("p", { cls: "ge-note", text: t("classroomNote") }),
        el("div", { cls: "toolbar", kids: [make] }), failed,
        field(t("schoolKey"), area, t("schoolKeyHint")), print];
    };

    FORMS.server = function (topic, m) {
      var make = button(t("generateKey"), function () {
        if (typeof m.get("key") === "string" && m.get("key").trim() &&
            !window.confirm(t("replacePairingKey"))) return;
        C.put(m, "key", C.generatePairingKey(window.crypto), ORDER.server);
        restructure(topic);
      });
      if (!window.crypto || !window.crypto.getRandomValues) make.disabled = true;
      return [el("div", { cls: "toolbar", kids: [make] }),
        field(t("pairingKey"), text(topic, m, "key", { order: ORDER.server }), t("pairingKeyHint")),
        field(t("serverName"), text(topic, m, "server", { order: ORDER.server, emptyDeletes: true }), t("serverNameHint"))];
    };

    FORMS.network = function (topic, m) {
      var out = [check(t("useWifi"), m.has("wifi"), function (on) {
        if (on) C.put(m, "wifi", new Map([["ssid", ""], ["hidden", false]]), ORDER.network);
        else m.delete("wifi");
        restructure(topic);
      })];
      if (!m.has("wifi")) return out.concat([el("p", { cls: "ge-note", text: t("noWifiNote") })]);
      var wifi = m.get("wifi");
      if (!isMap(wifi)) return out.concat([wrongPart(topic, function () { m.set("wifi", new Map([["ssid", ""]])); })]);
      var open = wifi.get("password") === "";
      return out.concat([
        field(t("ssid"), text(topic, wifi, "ssid", { order: ORDER.wifi }), t("ssidHint")),
        el("div", { kids: [
          field(t("wifiPass"), text(topic, wifi, "password", { password: true, emptyDeletes: true, order: ORDER.wifi, disabled: open }), t("wifiPassHint")),
          check(t("openWifi"), open, function (on) {
            if (on) C.put(wifi, "password", "", ORDER.wifi); else wifi.delete("password");
            restructure(topic);
          })] }),
        check(t("hidden"), wifi.get("hidden") === true, function (on) { C.put(wifi, "hidden", on, ORDER.wifi); changed(topic); }),
        check(t("showPasswords"), showPasswords, function (on) { showPasswords = on; render(topic); }),
        el("p", { cls: "ge-note", text: t("wifiNote") })]);
    };

    FORMS.admin = function (topic, m) {
      return [el("p", { cls: "ge-note", text: t("adminNote") }),
        field(t("admin"), text(topic, m, "password", { password: true, order: ORDER.admin }), t("adminHint")),
        check(t("showPasswords"), showPasswords, function (on) { showPasswords = on; render(topic); })];
    };

    function lines(topic, obj, key, keepEmpty) {
      var value = obj.get(key);
      var area = el("textarea", { rows: "4", spellcheck: "false", autocapitalize: "off",
        value: Array.isArray(value) ? value.map(shown).join("\n") : shown(value) });
      area.addEventListener("input", function () {
        var entries = area.value.split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
        if (entries.length || keepEmpty) C.put(obj, key, entries, ORDER.apps); else obj.delete(key);
        changed(topic);
      });
      return area;
    }

    FORMS.apps = function (topic, m) {
      var replace = m.has("apps");
      function mode(label, value) {
        var radio = el("input", { type: "radio", name: prefix + "apps-mode", checked: replace === value, on: { change: function () {
          if (value) { m.delete("add"); m.delete("remove"); C.put(m, "apps", [], ORDER.apps); }
          else m.delete("apps");
          restructure(topic);
        } } });
        return el("label", { cls: "check", kids: [radio, el("span", { text: label })] });
      }
      var out = [el("div", { cls: "checks", kids: [mode(t("appsModeChange"), false), mode(t("appsModeReplace"), true)] })];
      if (replace) return out.concat([field(t("apps"), lines(topic, m, "apps", true), t("appsHint"))]);
      return out.concat([el("div", { cls: "grid", kids: [
        field(t("add"), lines(topic, m, "add"), t("addHint")),
        field(t("removeApps"), lines(topic, m, "remove"), t("removeHint"))] })]);
    };

    function parseSpeed(value) {
      var s = value.trim().replace(",", ".");
      if (!s) return undefined;
      if (!/^-?\d+(\.\d+)?$/.test(s)) return value;
      var v = Number(s);
      return Number.isInteger(v) ? new C.PyFloat(v) : v;
    }

    FORMS.desktop = function (topic, m) {
      var marks = [];
      var bookmarks = m.get("bookmarks");
      if (m.has("bookmarks") && !Array.isArray(bookmarks)) marks.push(wrongPart(topic, function () { m.set("bookmarks", []); }));
      else (bookmarks || []).forEach(function (mark, i) {
        var remove = function () { bookmarks.splice(i, 1); if (!bookmarks.length) m.delete("bookmarks"); restructure(topic); };
        if (!isMap(mark)) { marks.push(item(t("bookmark") + " " + (i + 1), remove, [wrongPart(topic, function () { bookmarks[i] = new Map([["title", ""], ["url", ""]]); })])); return; }
        marks.push(item(t("bookmark") + " " + (i + 1), remove, [el("div", { cls: "grid", kids: [
          field(t("bmTitle"), text(topic, mark, "title", { order: ["title", "url"] })),
          field(t("bmUrl"), text(topic, mark, "url", { order: ["title", "url"] }), t("bmUrlHint"))] })]));
      });
      marks.push(button(t("addBookmark"), function () {
        list(m, "bookmarks", ORDER.desktop).push(new Map([["title", ""], ["url", ""]]));
        restructure(topic);
      }));
      var pointerPart;
      var pointer = m.get("pointer");
      if (m.has("pointer") && !isMap(pointer)) pointerPart = wrongPart(topic, function () { m.delete("pointer"); });
      else {
        var p = isMap(pointer) ? pointer : new Map();
        var speed = function (key) {
          return text(topic, p, key, { parse: parseSpeed, order: ORDER.pointer, inputmode: "decimal", after: function () {
            if (p.size && !m.has("pointer")) C.put(m, "pointer", p, ORDER.desktop);
            if (!p.size) m.delete("pointer");
          } });
        };
        pointerPart = el("div", { cls: "grid", kids: [field(t("touchpad"), speed("touchpad_speed"), t("speedHint")),
          field(t("mouse"), speed("mouse_speed"), t("speedHint"))] });
      }
      // The layout: "taskbar" stays written if the file had a layout (the stick then sets it).
      function layoutChoice(label, value) {
        var radio = el("input", { type: "radio", name: prefix + "layout", checked: (m.get("layout") === "dock") === (value === "dock"),
          on: { change: function () {
            if (value === "dock") C.put(m, "layout", "dock", ORDER.desktop);
            else if (m.has("layout")) m.set("layout", "taskbar");
            changed(topic);
          } } });
        return el("label", { cls: "check", kids: [radio, el("span", { text: label })] });
      }
      // The appearance: three choices; "Default" leaves the key out.
      var lookPart;
      var look = m.get("appearance");
      if (m.has("appearance") && !isMap(look)) lookPart = wrongPart(topic, function () { m.delete("appearance"); });
      else {
        var a = isMap(look) ? look : new Map();
        var choose = function (key, options) {
          var current = a.get(key);
          if (typeof current === "string" && !options.some(function (o) { return o[0] === current; })) options = options.concat([[current, current]]);
          var select = el("select", { kids: [el("option", { value: "", text: t("systemDefault") })].concat(options.map(function (o) {
            return el("option", { value: o[0], text: o[1] });
          })) });
          select.value = typeof current === "string" ? current : "";
          select.addEventListener("change", function () {
            if (select.value === "") a.delete(key);
            else C.put(a, key, select.value, ORDER.appearance);
            if (a.size && !m.has("appearance")) C.put(m, "appearance", a, ORDER.desktop);
            if (!a.size) m.delete("appearance");
            changed(topic);
          });
          return select;
        };
        var named = function (names) { return Object.keys(names).map(function (k) { return [k, names[k][german() ? 1 : 0]]; }); };
        lookPart = el("div", { cls: "grid", kids: [
          field(t("style"), choose("style", named(STYLE_NAMES))),
          field(t("accent"), choose("accent", named(ACCENT_NAMES))),
          field(t("selection"), choose("wallpaper", WALLPAPERS.map(function (w) { return [w[0], w[german() ? 2 : 1]]; })), t("selectionHint"))] });
      }
      return [field(t("accountName"), text(topic, m, "account_name", { emptyDeletes: true, order: ORDER.desktop }), t("accountNameHint")),
        el("fieldset", { kids: [el("legend", { text: t("bookmarks") })].concat(marks) }),
        field(t("wallpaper"), text(topic, m, "wallpaper", { emptyDeletes: true, order: ORDER.desktop }), t("wallpaperHint")),
        el("fieldset", { kids: [el("legend", { text: t("pointer") }), pointerPart] }),
        el("fieldset", { kids: [el("legend", { text: t("layout") }), el("div", { cls: "checks", kids: [
          layoutChoice(t("layoutTaskbar"), "taskbar"), layoutChoice(t("layoutDock"), "dock")] })] }),
        el("fieldset", { kids: [el("legend", { text: t("appearance") }), lookPart] }),
        check(t("schoolDaily"), m.get("daily_restart") === "on", function (on) {
          // "off" stays written if the file had the key.
          if (on) C.put(m, "daily_restart", "on", ORDER.desktop);
          else if (m.has("daily_restart")) m.set("daily_restart", "off");
          changed(topic);
        }),
        el("p", { cls: "ge-note", text: t("dailyRestartHint") }),
        keepFiles(topic, m, true)];
    };

    function lowerEq(a, b) { return typeof a === "string" && typeof b === "string" && a.toLowerCase() === b.toLowerCase(); }

    FORMS.rooms = function (topic, m) {
      var printers = m.get("printers"), rooms = m.get("rooms"), defined = [];
      function definedNames() {
        var list = m.get("printers");
        return Array.isArray(list) ? list.filter(isMap).map(function (p) { return p.get("name"); })
          .filter(function (n) { return typeof n === "string" && n; }) : [];
      }

      // Every list of printer names in the file (of the rooms and the default).
      function refLists() {
        var all = [];
        if (Array.isArray(m.get("rooms"))) m.get("rooms").forEach(function (r) { if (isMap(r) && Array.isArray(r.get("printers"))) all.push(r.get("printers")); });
        if (Array.isArray(m.get("default_printers"))) all.push(m.get("default_printers"));
        return all;
      }
      function renameRefs(from, to) {
        refLists().forEach(function (l) { l.forEach(function (n, i) { if (lowerEq(n, from)) l[i] = to; }); });
      }
      function dropRefs(name) {
        if (Array.isArray(m.get("rooms"))) m.get("rooms").forEach(function (r) {
          if (isMap(r) && Array.isArray(r.get("printers"))) {
            r.set("printers", r.get("printers").filter(function (n) { return !lowerEq(n, name); }));
            if (!r.get("printers").length) r.delete("printers");
          }
        });
        if (Array.isArray(m.get("default_printers"))) {
          m.set("default_printers", m.get("default_printers").filter(function (n) { return !lowerEq(n, name); }));
          if (!m.get("default_printers").length) m.delete("default_printers");
        }
      }
      // Checkboxes for the printers of OWNER[KEY] (a room, or the file).
      function choose(owner, key, order) {
        var chosen = Array.isArray(owner.get(key)) ? owner.get(key) : [];
        var names = defined.slice();
        chosen.forEach(function (n) { if (typeof n === "string" && !names.some(function (d) { return lowerEq(d, n); })) names.push(n); });
        if (!names.length) return el("p", { cls: "hint", text: t("noPrinters") });
        var boxes = names.map(function (name) {
          var known = defined.some(function (d) { return lowerEq(d, name); });
          return check(name + (known ? "" : t("undefinedPrinter")), chosen.some(function (n) { return lowerEq(n, name); }), function (on) {
            var l = Array.isArray(owner.get(key)) ? owner.get(key) : null;
            if (on) { if (!l) { l = []; C.put(owner, key, l, order); } l.push(name); }
            else if (l) {
              owner.set(key, l.filter(function (n) { return !lowerEq(n, name); }));
              if (!owner.get(key).length) owner.delete(key);
            }
            restructure(topic);
          });
        });
        var first = chosen.length && typeof chosen[0] === "string" ? el("p", { cls: "hint", text: t("firstDefault") + chosen[0] }) : null;
        return el("div", { kids: [el("div", { cls: "checks", kids: boxes }), first] });
      }

      var printerItems = [];
      if (m.has("printers") && !Array.isArray(printers)) printerItems.push(wrongPart(topic, function () { m.set("printers", []); }));
      else (printers || []).forEach(function (p, i) {
        var remove = function () {
          if (isMap(p)) dropRefs(p.get("name"));
          printers.splice(i, 1);
          if (!printers.length) m.delete("printers");
          restructure(topic);
        };
        if (!isMap(p)) { printerItems.push(item(t("printer") + " " + (i + 1), remove, [wrongPart(topic, function () { printers[i] = new Map([["name", ""], ["uri", ""]]); })])); return; }
        var order = ["name", "uri", "description", "location"], old = p.get("name");
        printerItems.push(item(t("printer") + " " + (i + 1), remove, [el("div", { cls: "grid", kids: [
          field(t("pName"), text(topic, p, "name", { order: order,
            after: function (v) { renameRefs(old, v); old = v; },
            onchange: function () { redrawRooms(); } }), t("pNameHint")),
          uriField(topic, p, order),
          field(t("pDesc"), text(topic, p, "description", { order: order, emptyDeletes: true })),
          field(t("pLoc"), text(topic, p, "location", { order: order, emptyDeletes: true }))] })]));
      });
      printerItems.push(button(t("addPrinter"), function () {
        list(m, "printers", ORDER.rooms).push(new Map([["name", ""], ["uri", ""]]));
        restructure(topic);
      }));

      // The rooms and the default printers; drawn again (without the printers
      // above, which keeps the focus) when a printer's name changes.
      function roomParts() {
      defined = definedNames();
      var roomItems = [];
      if (m.has("rooms") && !Array.isArray(rooms)) roomItems.push(wrongPart(topic, function () { m.set("rooms", []); }));
      else (rooms || []).forEach(function (r, i) {
        var remove = function () { rooms.splice(i, 1); if (!rooms.length) m.delete("rooms"); restructure(topic); };
        if (!isMap(r)) { roomItems.push(item(t("roomItem") + " " + (i + 1), remove, [wrongPart(topic, function () { rooms[i] = new Map([["name", ""]]); })])); return; }
        var extra = Array.from(r.keys()).filter(function (k) { return k !== "name" && k !== "printers"; });
        roomItems.push(item(t("roomItem") + " " + (i + 1), remove, [
          field(t("roomName"), text(topic, r, "name", { order: ORDER.room }), t("roomNameHint")),
          el("div", { cls: "field", kids: [el("span", { cls: "label", text: t("roomPrinters") }),
            r.has("printers") && !Array.isArray(r.get("printers")) ? wrongPart(topic, function () { r.delete("printers"); }) : choose(r, "printers", ORDER.room)] }),
          extra.length ? el("p", { cls: "hint", text: t("keeps") + extra.join(", ") }) : null]));
      });
      roomItems.push(button(t("addRoom"), function () {
        list(m, "rooms", ORDER.rooms).push(new Map([["name", ""]]));
        restructure(topic);
      }));

      var defaults = m.has("default_printers") && !Array.isArray(m.get("default_printers"))
        ? wrongPart(topic, function () { m.delete("default_printers"); }) : choose(m, "default_printers", ORDER.rooms);

      return [el("fieldset", { kids: [el("legend", { text: t("roomsList") })].concat(roomItems) }),
        el("fieldset", { kids: [el("legend", { text: t("defaults") }), el("p", { cls: "hint", text: t("defaultsHint") }), defaults] })];
      }
      var parts = roomParts();
      function redrawRooms() {
        var fresh = roomParts();
        parts.forEach(function (old, i) { old.replaceWith(fresh[i]); });
        parts = fresh;
      }

      return [el("p", { cls: "ge-note", text: t("roomsNote") }),
        el("fieldset", { kids: [el("legend", { text: t("printers") })].concat(printerItems) }),
        check(t("onlyReleased"), m.get("only_released_printers") === true, function (on) {
          if (on) C.put(m, "only_released_printers", true, ORDER.rooms);
          else m.delete("only_released_printers");
          changed(topic);
        }),
        el("p", { cls: "ge-note", text: t("onlyReleasedHint") })].concat(parts);
    };

    FORMS.netdrives = function (topic, m) {
      var note = el("p", { cls: "ge-note", text: t("netNote") });
      if (m.has("services") && !Array.isArray(m.get("services"))) {
        return [note, wrongPart(topic, function () { m.set("services", [C.newService()]); })];
      }
      var all = list(m, "services", ORDER.netdrives);
      var services = all.map(function (s, i) {
        var remove = function () { all.splice(i, 1); restructure(topic); };
        if (!isMap(s)) return item(t("service") + " " + (i + 1), remove, [wrongPart(topic, function () { all[i] = C.newService(); })]);
        var drives = s.get("drives"), driveItems = [];
        if (s.has("drives") && !Array.isArray(drives)) driveItems.push(wrongPart(topic, function () { s.set("drives", []); }));
        else (drives || []).forEach(function (d, j) {
          var removeDrive = function () { drives.splice(j, 1); restructure(topic); };
          if (!isMap(d)) { driveItems.push(item(t("drive") + " " + (j + 1), removeDrive, [wrongPart(topic, function () { drives[j] = new Map([["name", ""], ["url", ""]]); })])); return; }
          driveItems.push(item(t("drive") + " " + (j + 1), removeDrive, [el("div", { cls: "grid", kids: [
            field(t("dName"), text(topic, d, "name", { order: ORDER.drive }), t("dNameHint")),
            field(t("dUrl"), text(topic, d, "url", { order: ORDER.drive, parse: C.netdriveUrl }), t("dUrlHint"))] }),
            check(t("personal"), d.get("personal") === true, function (on) {
              // At most one personal drive: marking this one unmarks the others.
              if (on) all.forEach(function (other) {
                if (isMap(other) && Array.isArray(other.get("drives"))) other.get("drives").forEach(function (o) {
                  if (isMap(o)) o.delete("personal");
                });
              });
              if (on) C.put(d, "personal", true, ORDER.drive); else d.delete("personal");
              restructure(topic);
            })]));
        });
        driveItems.push(button(t("addDrive"), function () {
          list(s, "drives", ORDER.service).push(new Map([["name", ""], ["url", ""]]));
          restructure(topic);
        }));
        return item(t("service") + " " + (i + 1), remove, [
          el("div", { cls: "grid", kids: [
            field(t("sName"), text(topic, s, "name", { order: ORDER.service }), t("sNameHint")),
            field(t("domain"), text(topic, s, "domain", { order: ORDER.service, emptyDeletes: true }), t("domainHint"))] }),
          el("fieldset", { kids: [el("legend", { text: t("drives") })].concat(driveItems) })]);
      });
      return [note].concat(services, [button(t("addService"), function () {
        all.push(C.newService());
        restructure(topic);
      })]);
    };

    // --- Sections ---------------------------------------------------------------------

    function section(topic) { return sectionOf[topic]; }

    function rootOk(topic, data) { return isMap(data); }

    function render(topic) {
      var sec = section(topic), body = sec.querySelector(".topic-body");
      var words = TOPIC_TEXT[lang][topic], span = sec.querySelector(".topic > h2 span, .topic > h3 span");
      if (span) span.textContent = " \u2013 " + words[0];
      var data = views[topic], kids;
      if (!rootOk(topic, data)) {
        kids = [wrongPart(topic, function () { views[topic] = C.newModel(topic, lang); state[topic] = views[topic]; })];
      } else {
        kids = FORMS[topic](topic, data);
      }
      body.replaceChildren.apply(body, kids.filter(Boolean));
      sec.querySelector(".remove-file").textContent = t("removeFile");
      sec.querySelector("summary").textContent = t("showFile");
      refresh(topic);
    }

    function problemsOf(topic) { return state[topic] ? C.checkData(topic, state[topic]) : []; }

    function refresh(topic) {
      var sec = section(topic), data = state[topic], words = TOPIC_TEXT[lang][topic];
      sec.classList.toggle("is-written", !!data);
      sec.querySelector(".state").textContent = data ? t("written") : t("notWritten") + words[1];
      var problems = problemsOf(topic);
      var list = sec.querySelector(".problems");
      list.replaceChildren.apply(list, problems.map(function (p) { return el("li", { text: p.text(german()) }); }));
      var ok = sec.querySelector(".ok-line");
      ok.hidden = !data || problems.length > 0;
      ok.textContent = t("noProblems");
      var pre = sec.querySelector("pre");
      if (data) pre.replaceChildren.apply(pre, C.dumps(data).replace(/\n$/, "").split("\n").map(function (l) { return el("span", { text: l }); }));
      sec.querySelector("details").hidden = !data;
      var dl = sec.querySelector(".download");
      dl.hidden = !data;
      dl.disabled = problems.length > 0;
      dl.textContent = t("download") + topic + ".json";
      sec.querySelector(".remove-file").hidden = !data;
      var why = sec.querySelector(".why");
      why.hidden = !data || !problems.length;
      why.textContent = t("fixFirst");
      if (opts.onChange) opts.onChange();
    }

    function written() { return topics.filter(function (topic) { return state[topic]; }); }

    function buildSections() {
      topics.forEach(function (topic) {
        var head = opts.heading === false ? null
          : el(opts.heading || "h2", { id: prefix + "h-" + topic, kids: [el("code", { text: topic + ".json" }), el("span")] });
        var sec = el("section", { cls: "topic", "data-topic": topic, kids: [
          head,
          el("p", { cls: "state" }),
          el("div", { cls: "topic-body" }),
          el("ul", { cls: "problems" }),
          el("p", { cls: "ok-line" }),
          el("details", { cls: "preview", kids: [el("summary"), el("pre", { cls: "file" })] }),
          el("div", { cls: "ge-actions", kids: [
            el("button", { type: "button", cls: "primary download", on: { click: function () { downloadOne(topic); } } }),
            el("button", { type: "button", cls: "remove-file", on: { click: function () {
              state[topic] = null; views[topic] = C.newModel(topic, lang); render(topic);
            } } }),
            el("span", { cls: "hint why" })] })] });
        if (head) sec.setAttribute("aria-labelledby", head.id);
        else sec.setAttribute("aria-label", topic + ".json");
        sectionOf[topic] = sec;
        opts.host.appendChild(sec);
      });
    }

    // --- Saving -------------------------------------------------------------------------

    function bytesOf(topic) { return new TextEncoder().encode(C.dumps(state[topic])); }
    function downloadOne(topic) {
      if (!state[topic] || problemsOf(topic).length) return;
      save(topic + ".json", bytesOf(topic), "application/octet-stream");
    }
    function downloadZip() {
      var topics = written();
      if (!topics.length || topics.some(function (x) { return problemsOf(x).length; })) return;
      save("goldfish-config.zip", C.zip(topics.map(function (x) { return { name: x + ".json", data: bytesOf(x) }; }), new Date()), "application/zip");
    }

    // --- Opening --------------------------------------------------------------------------

    function open(files) { return expand(files).then(openEntries); }

    // Opens a text as a file, for example an example shown on the page; LABEL
    // names it in the report.
    function openText(topic, label, text) {
      openEntries([{ name: label, base: topic + ".json", bytes: new TextEncoder().encode(text) }]);
    }

    function openEntries(entries) {
        report = [];
        var seen = {};
        entries.forEach(function (entry) {
          var base = entry.base || entry.name.replace(/^.*[\\/:] ?/, "");
          if (entry.error) { report.push({ name: entry.name, key: entry.error }); return; }
          var topic = C.topicOf(base);
          if (!topic) {
            report.push({ name: entry.name, key: /\.(jpe?g|png)$/i.test(base) ? "picture" : "unknownFile" });
            return;
          }
          if (topics.indexOf(topic) < 0) { report.push({ name: entry.name, key: "otherFile" }); return; }
          var result = C.checkFile(topic, base, entry.bytes);
          if (!result.data) { report.push({ name: entry.name, key: "notLoaded", problems: result.problems }); return; }
          if (seen[topic]) report.push({ name: seen[topic], key: "replacedBy" });
          seen[topic] = entry.name;
          state[topic] = views[topic] = C.upgrade(topic, result.data);
          report.push({ name: entry.name, key: result.problems.length ? "loadedProblems" : "loaded", problems: result.problems });
          render(topic);
        });
        renderReport();
    }

    function renderReport() {
      var host = opts.reportHost;
      if (!host) return;
      if (!report.length) { host.replaceChildren(); return; }
      host.replaceChildren(el("div", { kids: [el(opts.heading === "h2" || !opts.heading ? "h2" : "h3", { text: t("reportHead") }), el("ul", { kids: report.map(function (r) {
        var kids = [el("b", { text: r.name }), " \u2013 " + t(r.key)];
        if (r.problems && r.problems.length) kids.push(el("ul", { kids: r.problems.map(function (p) { return el("li", { text: p.text(german()) }); }) }));
        return el("li", { kids: kids });
      }) })] }));
    }

    function setLanguage(value) {
      lang = value;
      topics.forEach(render);
      renderReport();
    }

    function startFresh() {
      topics.forEach(function (topic) { state[topic] = null; views[topic] = C.newModel(topic, lang); });
      report = [];
      topics.forEach(render);
      renderReport();
    }

    topics.forEach(function (topic) { state[topic] = null; views[topic] = C.newModel(topic, lang); });
    buildSections();
    topics.forEach(render);

    return {
      lang: function () { return lang; }, t: t, setLanguage: setLanguage, startFresh: startFresh,
      open: open, openText: openText, written: written, problemsOf: problemsOf,
      downloadOne: downloadOne, downloadZip: downloadZip
    };
  }

  var instances = 0;
  return { T: T, create: create, el: el, save: save, dropTarget: dropTarget };
})();
