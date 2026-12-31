Goldfish OS - settings for the devices installed from this stick
Deutsch: siehe unten.

Copy the files you need from this folder to the top level of this drive
(GOLDFISH), next to inventory.csv, and edit them with any text editor
(Notepad, TextEdit). Only the files at the top level count; every file is
optional. Without a file the default applies:

  device.json     room and number of ONE device (without it the installer
                  asks for them; do not use it for several devices);
                  "role": "teacher" makes it the teacher PC of its room
  network.json    the Wi-Fi network and its password (without it: network
                  cable only; without the password the installer asks)
  admin.json      "root_password": the main password for everything (user
                  root, boot menu); "password": the admin password for
                  teaching (account admin). Two different ones, at least 12
                  characters; the installer refuses "change-me" and asks for
                  one that is missing. Leave out a line you do not want here.
  apps.json       "add"/"remove" change the system's app list, or "apps"
                  replaces it (without it: the system's app list)
  desktop.json    Firefox bookmarks, wallpaper (a JPEG or PNG picture next
                  to the file, at most 20 MB), pointer speeds (-1.0 to 1.0)
  rooms.json      the rooms (the installer shows them; the room is typed)
                  and the printers of each room; "default_printers" for
                  any other room (without it: printers are found in the
                  network)
  netdrives.json  network drives for the sign-in window "Meine Dateien"
                  (without it: the window does not start)
  classroom.json  the school key of the app "Klassenraum" (view, control,
                  lock and switch the devices of a room); generate it ONCE with
                  config-editor.html ("Generate key") and put the same file
                  on every stick of the school. The installer refuses
                  "generate-me". Without it: no classroom management.
  server.json     the pairing key of the school server and its device name
                  ("server": "r12-01"); generate the key ONCE with
                  config-editor.html and put the same file on every stick.
                  The installer refuses "generate-me".

The installer checks every file before it erases anything and names the
file, the line and the reason of a problem. Write true/false and numbers
without quotes, texts in double quotes, and no comma after the last entry.
Save as UTF-8 (the default of Notepad; "Unicode" works too); a name that
Windows saved as ".json.txt" is fine. admin.json and network.json hold
passwords, classroom.json and server.json secret keys: keep the stick in a safe place.
Details: https://goldfish-os.de/config/

config-editor.html opens in any browser and fills in and checks these files
without the internet; nothing leaves the computer.

Deutsch: Die benötigten Dateien aus diesem Ordner auf die oberste Ebene des
Laufwerks GOLDFISH kopieren (neben inventory.csv) und mit einem Texteditor
anpassen. Nur Dateien auf der obersten Ebene zählen, jede ist optional.
device.json nur für EIN Gerät verwenden (ohne die Datei fragt der Installer
nach Raum und Nummer). In admin.json steht unter root_password das
Hauptpasswort (für alles) und unter password das Admin-Passwort (für den
Unterricht): zwei verschiedene, mindestens 12 Zeichen. admin.json und network.json enthalten Passwörter,
classroom.json und server.json geheime Schlüssel: den Stick sicher
aufbewahren. classroom.json und server.json EINMAL mit config-editor.html erzeugen ("Schlüssel erzeugen")
und dieselben Dateien auf jeden Stick der Schule legen.
Der Installer prüft alle Dateien, bevor er etwas löscht, und nennt bei
einem Fehler Datei, Zeile und Grund.
config-editor.html öffnet sich in jedem Browser und füllt die Dateien ohne
Internet aus und prüft sie.
