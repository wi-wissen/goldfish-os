# Hardware test: classroom management

A checklist for testing the classroom management (app *Klassenraum*) of release
**v3.0-beta1** on real devices that are **already installed** and get the new version
as an automatic update. Tick the boxes, note what differs, and keep a photo or
screenshot of anything unexpected. Everything the virtual machine can check was checked
there; the last section lists what only real hardware shows.

## What you need

- At least three installed devices in one room, in the same network: one becomes the
  teacher PC, the others are pupil devices, **connected by cable** (needed for switching
  on). A fourth device helps for the checks at the end.
- An installer stick (any version) with the drive **GOLDFISH**, holding **all the
  school's configuration files** you use today (`apps.json`, `desktop.json`,
  `rooms.json`, `netdrives.json`, `network.json`, `admin.json`, whatever you have).
  *Vom Stick einlesen* sets `apps.json`, `desktop.json`, `rooms.json`, `netdrives.json`
  and `classroom.json` that are missing on the stick back to the default.
- A computer with a current browser (Firefox, Chrome, Edge or Safari) for the editor.
- The admin password of the devices.

## The way in: four steps

### 1. The update

- [ ] Switch every device on. It downloads the new version in the background; to speed
      it up, open **Device Info** and press *Check for updates now*. When it says an
      update is waiting, restart the device.
- [ ] After the restart Device Info shows the new version. Apps, bookmarks, rooms,
      printers, network drives and the Wi-Fi are as before.
- [ ] Without `classroom.json` nothing of the classroom management shows: no app
      *Klassenraum* in the start menu, no indicator in the taskbar.
- [ ] If a device does not get the update (for example one of a much older version),
      install it again with the release's stick and go on.

### 2. Make `classroom.json` once (on the computer with the browser)

- [ ] Open <https://goldfish-os.wi7.net/de/config/classroom/> (or
      `examples/config-editor.html` on the stick, section *classroom.json*).
- [ ] Press **Schlüssel erzeugen**. A key appears, and below it its fingerprint
      (`SHA256:...`). Note its first eight characters: ______
- [ ] *Keine Fehler gefunden*; press **Herunterladen: classroom.json**.
- [ ] Copy `classroom.json` to the top level of the stick's drive GOLDFISH, next to the
      other files. Eject the stick properly. Make the key only once: every device needs
      the same file.

### 3. *Vom Stick einlesen* on every device

On each device, the teacher PC included:

- [ ] Sign in as `admin`, open **Device setup** (*Geräte-Einrichtung*), plug in the
      stick and press **Vom Stick einlesen**. The question lists *Schulschlüssel
      (classroom.json)* under *Vom Stick*, and *Nicht auf dem Stick, zurück auf Standard*
      names nothing the school uses. Press *Übernehmen*.
- [ ] The page *Gerät* shows under *Klassenraum-Verwaltung*, *Schulschlüssel* the
      fingerprint you noted (not *Nicht eingerichtet*).
- [ ] Apps, bookmarks, rooms and network drives are as before.

### 4. Switch on *Lehrerrechner* on the teacher PC

On the teacher's device only:

- [ ] *Device setup*, page *Gerät*: switch on **Lehrerrechner**, press **Übernehmen**.
      The message says that it is now the teacher PC.
- [ ] Sign out of `admin` (or restart); the shared account `schule` signs in. The start
      menu has **Klassenraum** (*All apps*).

## Checklist of every function

### Overview

- [ ] **Klassenraum** opens on the teacher PC **without a password**.
- [ ] The header shows the teacher PC's room (*Raum r204* or yours). Every switched-on
      pupil device of the room appears as a tile with a small picture of its screen,
      sorted by seat; the teacher PC itself is not among them.
- [ ] Change something on a pupil device (open an app, move a window): its picture
      follows within about a second.
- [ ] The room menu lists the rooms of `rooms.json` and rooms found in the network;
      switching rooms shows only that room's devices, switching back works.
- [ ] A tile without a picture says why: *Ausgeschaltet oder nicht im Netz*,
      *Bildschirm ist aus* (let a screen blank), *Kein Bild: keine Sitzung*.
- [ ] Restart a pupil device with the app open: after the restart its tile is marked
      **Neu gestartet**, with a notification; a click on the tile removes the mark. A
      device switched on later is marked **Neu**.
- [ ] The tile's menu (right click or the three dots) reads, in this order: *Ansehen,
      Steuern | Sperren, Entsperren | Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks
      gesperrt, Mediengeräte gesperrt | Bildschirm zeigen, Im Fenster zeigen | Meldung
      entfernen | Einschalten, Neu starten, Ausschalten*. **Geräte** in the header bar:
      the switches *Internet gesperrt*, *Netzlaufwerke gesperrt*, *USB-Sticks gesperrt*
      and *Mediengeräte gesperrt*, *Bildschirm zeigen, Im Fenster zeigen*, *Alle Meldungen
      entfernen*, *Alle einschalten, Alle neu starten, Alle ausschalten*.
- [ ] Note how long the app takes from opening until all tiles have pictures: ______

### What the pupil devices show

- [ ] While the app is open, every pupil device shows **Fernansicht aktiv** next to the
      clock, and no orange recording dot of GNOME. After closing the app it disappears
      within a few seconds.

### Seating plan

- [ ] **Anordnen**: drag a few tiles so they match the room, with an empty column as an
      aisle; **Fertig**. Restart the teacher PC: the arrangement is still there.
- [ ] A device without a place (switched on for the first time) appears after the
      arranged ones.

### Lock

- [ ] **Alle sperren**: every pupil device shows a dark cover with **Bildschirm ist
      gesperrt** on every monitor (try one device with a second monitor or a projector).
- [ ] On a locked device keyboard and mouse do nothing: no typing, no clicks, no Super
      key, no Alt+Tab, no Ctrl+Alt+Delete, no switching to a text console. Keys that got
      through: ______
- [ ] The tiles show a lock. **Alle entsperren** removes every cover; the apps behind
      it are as before.
- [ ] One device: tile menu, *Sperren*, then *Entsperren*.
- [ ] Lock one device and **close the app**: it stays locked. Open the app and unlock it.
- [ ] Lock one device and **restart it**: afterwards it is unlocked.

### Large view (*Ansehen*)

- [ ] Click a tile: the large view of that screen opens, sharp enough to read text.
      Delay of a movement on the pupil device: ______
- [ ] The arrows in the header bar go to the previous and next seat; the back arrow
      returns to the overview. The button there locks and unlocks just this device.
- [ ] Its menu (three dots) has *Internet gesperrt, Netzlaufwerke gesperrt, USB-Sticks
      gesperrt, Mediengeräte gesperrt | Meldung
      entfernen | Einschalten, Neu starten, Ausschalten* for this device.
- [ ] Play a video on the pupil device: the large view follows, coarser but smooth
      enough to see what plays. How it looks: ______
- [ ] In *Ansehen*, clicks and keys in the app's window do nothing on the pupil device;
      its taskbar still shows **Fernansicht aktiv**.

### Remote control (*Steuern*)

- [ ] Switch to **Steuern** (or *Steuern* in the tile's menu), click into the picture
      and type: the text appears on the pupil device where you clicked. Right click and
      scrolling work.
- [ ] Meanwhile the pupil device shows an orange **Fernsteuerung aktiv** instead of
      *Fernansicht aktiv*, and no other sharing indicator or stop button. Mouse and
      keyboard of the pupil device keep working.
- [ ] *Steuern* is greyed out while the device is locked; locking it while controlling
      switches back to *Ansehen*, the cover is on and *Fernsteuerung aktiv* disappears.
- [ ] Back arrow or *Ansehen*: no key stays held on the pupil device (type there to
      check).

### Showing the teacher's screen (*Bildschirm zeigen*)

- [ ] **Geräte**, *Bildschirm zeigen*: every pupil device shows the teacher's screen
      in full screen within a few seconds, with the teacher's pointer; text is sharp.
      Keyboard and mouse of the pupil devices do nothing (try Super, Alt+Tab, Alt+F4,
      Ctrl+Alt+F3). The app's window minimises itself at the start, so the pupils
      never see the tiles; the teacher PC's taskbar shows the orange *Bildschirm wird
      gezeigt*. Opened again, the app has no banner; **Geräte** offers only *Zeigen
      beenden*, the tiles have a mark.
- [ ] Open a document on the teacher PC and scroll: the pupil devices follow within
      about a second; the teacher PC stays fluid. With the whole room connected note
      the processor load of the teacher PC while scrolling (System Monitor): ______
- [ ] Click *Bildschirm wird gezeigt* in the teacher PC's taskbar, then *Zeigen beenden*:
      every device is back on its own screen at once. Start again and end with
      *Zeigen beenden* in **Geräte**: the same. The menu has no other entry.
- [ ] **Geräte**, *Im Fenster zeigen*: every device gets a window *Lehrerrechner* in
      front; the pupil can move, resize, minimise and close it and work beside it.
      Closing it on one device: its tile loses the mark, the others keep showing.
- [ ] A tile's menu, *Bildschirm zeigen*: only that device shows it; *Zeigen beenden*
      in the same menu ends it.
- [ ] While the screen is shown in full screen: close the app's window, or restart
      the teacher PC. The pupil devices are back on their own screens within half a
      minute at most.
- [ ] Restart a pupil device while the screen is shown to all: after the restart it
      shows the teacher's screen again.
- [ ] *Alle sperren* while the screen is shown in full screen: the devices keep
      showing the teacher's screen; after *Beenden* they show *Bildschirm ist
      gesperrt*.

### Switching off, restarting, switching on

Before: in the **BIOS/UEFI setup** of each pupil device enable *Wake on LAN* (also
*Power on by PCI-E*, *Resume by LAN*; on some devices *ErP/EuP* or *Deep Sleep* must be
off). Each device must have been shown in the app once while on, so the teacher PC
knows it.

- [ ] Tile menu, **Neu starten**: a question, then the device restarts at once, also
      with an unsaved document open (unsaved work is lost).
- [ ] **Geräte**, **Alle ausschalten**: the question names the number of devices; after
      confirming, all pupil devices switch off. Their tiles stay with *Ausgeschaltet
      oder nicht im Netz* and a button **Einschalten**.
- [ ] **Einschalten** on one tile: that device starts within about a minute.
      **Geräte**, **Alle einschalten**: all devices of the room start. Devices that did
      not start: ______
- [ ] Close the app, restart the teacher PC, open the app: devices that are off are
      still shown and can be switched on.

### Internet and network drives

- [ ] **Geräte**, switch **Internet gesperrt** on: on the pupil devices a website (for
      example wikipedia.org) does not load, a video already playing stops within a few
      seconds; printing, **Meine Dateien** and the app keep working. The pupil's
      taskbar shows a white icon of the block next to network, volume and power; a
      click there opens Quick Settings with the row *Internet gesperrt* (same icon) at the top; the tiles
      show a mark.
- [ ] Restart one pupil device while the switch is on: when it is back, the app says
      *... Internet wieder gesperrt* and the device has no internet.
- [ ] Close the app with the switch on: the pupil device keeps the icon and *Internet
      gesperrt* in Quick Settings; after a restart it has internet again.
- [ ] Switch **Internet gesperrt** off: websites load again.
- [ ] With a pupil signed in to **Meine Dateien**, switch **Netzlaufwerke gesperrt** on:
      the drives disappear from Files; signing in says *Die Laufwerke sind gerade
      gesperrt.* Switched off, signing in works again. USB sticks are not affected.
- [ ] With a USB stick open in Files on a pupil device, switch **USB-Sticks gesperrt**
      on: the stick's folder closes; a click on the stick in the sidebar says that
      access is not permitted and asks for no password; Quick Settings say *USB-Sticks
      gesperrt*. Also with an SD card and an external disk. Switched off, the
      stick opens again without plugging it in again.
- [ ] Connect a real phone (Android, file transfer allowed on the phone) and a camera
      to a pupil device and open them in Files. Switch **Mediengeräte gesperrt** on:
      the folder closes and the device cannot be opened; plugged in again, still not.
      Webcam, microphone and headset keep working. Switched off, the phone opens again
      (the phone may ask again whether to allow file transfer). Note the phone and
      camera models: ______
- [ ] An iPhone: note whether Files shows its photos before, and whether the block
      closes them: ______
- [ ] Restart a pupil device with all switches off in the app: stick and phone open.
- [ ] One device only: tile menu, the four check items; the other devices are not
      affected.
- [ ] On a blocked pupil device, as `schule` in a terminal:
      `firewall-cmd --policy goldfish-classroom-nointernet --add-disable` is refused
      and the internet stays blocked.

### *Melden*

- [ ] On a pupil device click **Fernansicht aktiv**, choose **Frage**: its tile shows
      *1.* and the sign at the top right. A second device chooses **Fertig**: *2.*. The
      first changes to **Pause**: it stays *1.*. A second click on the checked sign in
      the pupil's menu takes it back.
- [ ] While you control a device (*Steuern*) and its internet is blocked, its pupil
      clicks **Fernsteuerung aktiv**: the menu shows *Melden* with the seven signs; a sign raised there shows on the tile.
- [ ] Click a sign on a tile: it is removed. **Geräte**, **Alle Meldungen entfernen**
      removes the rest. Close the app: the pupils' indicators and signs disappear.

### Who may use it

- [ ] On a **pupil device** (signed in as `schule`) open **Klassenraum**: it asks for
      the **admin password**. *Cancel* gives *Nicht berechtigt*; the right password
      opens the app. Open it again: it asks again.
- [ ] On the teacher PC switch **Lehrerrechner** off (*Übernehmen*): the app asks for
      the admin password there too, and the device appears as a tile on other devices.
      Switch it back on.
- [ ] A device **without** the key (read a stick without `classroom.json` on it): no
      app *Klassenraum*, it does not appear in the app of other devices, no indicator.

## What only real hardware shows

- [ ] **Wake-on-LAN**: whether each model starts from *Einschalten*, and which firmware
      setting it needs. Note model and setting: ______
- [ ] **Keyboard while controlling**: with the teacher PC and the pupil devices on the
      German layout, type **ä ö ü ß**, **@** (AltGr+Q), **€**, **< >**, Shift and
      Caps Lock in *Steuern*; they must arrive as typed. Super and Alt+Tab go to the
      pupil device (note whether the teacher PC asks to allow it once): ______
- [ ] **Wi-Fi**: devices on Wi-Fi appear in the app and can be viewed, locked and
      controlled; switching on works only by cable. Note Wi-Fi or cable per device and
      whether the teacher PC found them: ______
- [ ] **Load on old PCs**: on the oldest pupil device, with the app open and a large
      view on it (also with a video), the device stays usable. Note the model and how
      it felt: ______
- [ ] **Network**: a device in another network segment does not appear; the traffic of
      one large view stays at or below about 1 Mbit/s (optional, with a second PC).
- Real printers are out of scope of this test.

- [ ] **Secrets and the TPM** (a device with a TPM 2.0 and Wi-Fi, installed from the
  stick with `network.json`, or updated): `sudo
  /usr/libexec/goldfish/goldfish-secrets status` says `TPM 2.0: yes` and `encrypted`
  for every file that is there; the device **joins the Wi-Fi** after a restart (the VM
  tests have no Wi-Fi card: this is checked only here); after a firmware update it
  still does. On a device without a TPM 2.0 the status says `TPM 2.0: no` and `plain`,
  and Wi-Fi works as before.

## Report back

- The version shown in Device Info.
- Every box that is not ticked, with what happened instead.
- The notes on timings, keys, Wake-on-LAN, Wi-Fi and load.
