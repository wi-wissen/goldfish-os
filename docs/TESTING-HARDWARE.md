# Hardware test: classroom management

A checklist for testing the classroom management (app *Klassenraum*) on real devices
that are **already installed** and get the new version as an update. Tick the boxes,
note what differs, and keep a photo or screenshot of anything unexpected.

What is described here is stage 1: overview, lock, large view. The places where later
stages add their checks are marked with TODO comments.

## What you need

- At least three installed devices in one room, in the same network (the same Wi-Fi or
  the same cable network): one becomes the teacher PC, the others are pupil devices.
  A fourth device in another room, or a device that is not set up, helps for the checks
  at the end.
- An installer stick (any version) with the drive **GOLDFISH**, holding **all the
  school's configuration files** you use today (`apps.json`, `desktop.json`,
  `rooms.json`, `netdrives.json`, `network.json`, `admin.json`, whatever you have).
  *Read from stick* sets `apps.json`, `desktop.json`, `rooms.json`, `netdrives.json`
  and `classroom.json` that are missing on the stick back to the default.
- A computer with a current browser (Firefox, Chrome, Edge or Safari) for the editor.
- The admin password of the devices.

## 1. Get the update onto the devices

- [ ] Switch every device on. It downloads the new version in the background; to speed
      it up, open **Device Info** and press *Check for updates now*.
- [ ] When Device Info says an update is waiting, restart the device.
- [ ] After the restart Device Info shows the new version (compare it with the latest
      build on GitHub).
- [ ] Without `classroom.json` nothing of the classroom management shows yet: no app
      *Klassenraum* in the start menu, no indicator in the top bar.
- [ ] Within a few minutes after the restart the new app **Connections** (*Verbindungen*,
      RDP and VNC client) is installed, under *All apps* in the start menu. Optional:
      connect to a Windows server with RDP.
- [ ] Sign in as `admin` and open **Device setup**: the page *Rooms* (*Räume*) has a
      location pin as its icon, no longer a printer.

## 2. Make the school key (once, on the computer with the browser)

- [ ] Open <https://goldfish-os.wi7.net/de/config/classroom/> (or `examples/config-editor.html`
      on the stick, section *classroom.json*).
- [ ] Press **Schlüssel erzeugen**. A key appears, and below it its fingerprint
      (`SHA256:...`). Note the first eight characters of the fingerprint.
- [ ] *Keine Fehler gefunden*; press **Herunterladen: classroom.json**.
- [ ] Copy `classroom.json` to the top level of the stick's drive GOLDFISH, next to the
      other files. Eject the stick properly.
- [ ] Optional: open the downloaded file with the editor again (*Eigene Datei öffnen*):
      no problems, same fingerprint.

## 3. Read the key on every device

On each device, the teacher PC included:

- [ ] Sign in as `admin`, open **Device setup** (*Geräte-Einrichtung*), plug in the
      stick and press **Vom Stick einlesen**. The question lists *Schulschlüssel
      (classroom.json)* under *Vom Stick*, and *Nicht auf dem Stick, zurück auf Standard*
      names nothing the school uses. Press *Übernehmen*.
- [ ] Afterwards the page *Gerät* shows under *Klassenraum-Verwaltung*, *Schulschlüssel*
      the same fingerprint as the editor (not *Nicht eingerichtet*).
- [ ] Apps, bookmarks, rooms and network drives are as before (the stick held all
      files).

## 4. Choose the teacher PC

On the teacher's device only:

- [ ] *Device setup*, page *Gerät*: switch on **Lehrerrechner**, press **Übernehmen**.
      The message says that it is now the teacher PC.
- [ ] Sign out of `admin` (or restart); the shared account `schule` signs in.
- [ ] The start menu has **Klassenraum** (*All apps*).

## 5. The app on the teacher PC

- [ ] Open **Klassenraum**: it opens **without a password**.
- [ ] The header shows the teacher PC's room (*Raum r204* or yours).
- [ ] Every switched-on pupil device of the room appears as a tile with its name and a
      small picture of its screen, sorted by seat (the number in the device name).
- [ ] The teacher PC itself is **not** among the tiles.
- [ ] Change something on a pupil device (open an app, move a window): its picture in
      the app follows within about a second. A still screen keeps its last picture.
- [ ] The room menu lists the rooms of `rooms.json` and rooms found in the network;
      switching to another room shows only that room's devices, switching back works.
- [ ] Note how long the app takes from opening until all tiles have pictures: ______

## 6. What the pupil devices show

- [ ] While the app is open, every pupil device shows **Fernansicht aktiv** in the top
      bar, and no orange recording dot of GNOME.
- [ ] After closing the app on the teacher PC, the indicator disappears within a few
      seconds.

## 7. Lock

- [ ] **Alle sperren**: every pupil device shows a dark cover with **Bildschirm ist
      gesperrt** on every monitor (try one device with a second monitor or a projector).
- [ ] On a locked device keyboard and mouse do nothing: no typing into apps, no clicks,
      no Super key, no Alt+Tab, no Ctrl+Alt+Delete menu or sign-out. Note any key that
      gets through: ______
- [ ] The tiles in the app show the lock.
- [ ] **Alle entsperren**: every cover disappears, the apps behind it are as before.
- [ ] One device: right-click its tile, *Sperren*; only that device is locked. *Entsperren*
      unlocks it. The same with the tile's menu button.
- [ ] Lock one device, **close the app**: the device stays locked. Open the app again
      and unlock it.
- [ ] Lock one device and **restart it**: after the restart it is unlocked.

## 8. Large view

- [ ] Click a tile: the large view of that screen opens (with the pointer).
      Movement on the pupil device shows with little delay; note the delay: ______
- [ ] The button there locks and unlocks just this device.
- [ ] The back arrow returns to the overview.

- [ ] The large view is sharp: text on the pupil screen is readable at full window size.
- [ ] The arrows in the header bar go to the previous and next seat.
- [ ] Play a video on the pupil device: the large view follows, coarser but smooth
      enough to see what plays. Note how it looks: ______
- [ ] With the large view open, the pupil top bar still shows only **Fernansicht aktiv**;
      clicks and keys in the app's window do nothing on the pupil device.
- [ ] **Steuern**: click into the picture and type; the text appears on the pupil device
      where you clicked. Try a right click, scrolling, Shift and an umlaut (ä), and Super
      or Alt+Tab (they should go to the pupil device, not the teacher PC; note whether
      the teacher PC asks to allow it): ______
- [ ] Meanwhile the pupil top bar shows an orange **Lehrkraft steuert**, and GNOME shows
      no other sharing indicator or stop button. The pupil can still use mouse and keyboard.
- [ ] **Steuern** is greyed out while the device is locked; locking it while controlling
      switches back to *Ansehen* and the orange indicator disappears.
- [ ] Back arrow or *Ansehen*: no key stays held on the pupil device (type there to check).
- [ ] Optional, with a second PC: the network traffic of one large view stays at or
      below about 1 Mbit/s, also with a video. Note it: ______

## 9. Devices coming and going

- [ ] With the app open, restart a pupil device: its tile says why it has no picture
      (*Ausgeschaltet oder nicht im Netz*), and after the restart it is marked
      **Neu gestartet** with a notification *Gerät ... wurde neu gestartet*. A click on the
      tile removes the mark.
- [ ] Switch on a device of the room that was off: it appears marked **Neu**, with the
      notification *Gerät ... ist neu dazugekommen*.
- [ ] Let a pupil device's screen blank: the tile
      says *Bildschirm ist aus*.
- [ ] Switch a pupil device off: its tile says *Ausgeschaltet oder nicht im Netz*.

## 9a. Switching on and off, internet, drives, Melden

Before: in the **BIOS/UEFI setup** of each pupil device enable *Wake on LAN* (also
*Power on by PCI-E*, *Resume by LAN*; on some devices *ErP/EuP* or *Deep Sleep* must be
off). Pupil devices are connected **by cable**. Each device must have been connected to
the app once (open the app while it is on), so the teacher PC knows its address.

- [ ] Right click on a tile, **Neu starten**: a question, *Neu starten*: the device
      restarts at once, also with an unsaved document open (unsaved work is lost).
- [ ] **Geräte**, **Alle ausschalten**: the question names the number of devices;
      after confirming, all pupil devices switch off. Their tiles stay with
      *Ausgeschaltet oder nicht im Netz* and a button **Einschalten**.
- [ ] **Einschalten** on one tile: that device starts within about a minute. **Geräte**,
      **Alle einschalten**: all devices of the room start. If one does not: Wake-on-LAN
      in its firmware, the cable, or a switch that blocks broadcasts. Note the devices
      that did not start: ______
- [ ] Close the app, restart the teacher PC, open the app: the devices that are off are
      still shown and can be switched on.
- [ ] **Geräte**, switch **Internet gesperrt** on: on the pupil devices a website (new tab,
      e.g. wikipedia.org) does not load, a video already playing stops within a few
      seconds; printing and **Meine Dateien** still work. The top bar's indicator shows an
      orange mark; its menu says *Internet ist gesperrt*. The tiles show a mark.
- [ ] Restart one pupil device while the switch is on: after it is back, the app shows
      *... Internet wieder gesperrt* and the device has no internet.
- [ ] Close the app with the switch on: the pupil device shows *Internet ist gesperrt* in
      the top bar; restart it: it has internet again.
- [ ] Switch **Internet gesperrt** off: websites load again.
- [ ] With a pupil signed in to **Meine Dateien**, switch **Laufwerke gesperrt** on: the
      drives disappear from Files; signing in says *Die Laufwerke sind gerade gesperrt.*
      Switch it off: signing in works again.
- [ ] One device only: tile menu, **Internet gesperrt** / **Laufwerke gesperrt** as check
      items; the other devices are not affected.
- [ ] On a pupil device click **Fernansicht aktiv**, choose **Frage**: the tile shows
      *1.* and a hand at the top right. A second device chooses **Fertig**: *2.* and a
      check mark. The first changes to **Pause**: it stays *1.*. Click the badge: it is
      removed; **Geräte**, **Alle Meldungen entfernen** removes the rest. A second click
      on the checked sign in the pupil's menu takes it back.
- [ ] Close the app: the pupils' indicators and their signs disappear.

## 10. Who may use it

- [ ] On a **pupil device** (signed in as `schule`) open **Klassenraum** from the start
      menu: it asks for the **admin password**. A wrong password or *Cancel* gives
      *Nicht berechtigt*; the right one opens the app, which then works like on the
      teacher PC. Open it again: it asks again.
- [ ] On the teacher PC switch **Lehrerrechner** off again (*Device setup*, *Übernehmen*):
      the app now asks for the admin password there too, and the device appears as a
      tile on other devices. Switch it back on.
- [ ] A device **without** the key (one that did not read the stick, or one where you
      read a stick without `classroom.json`): no app *Klassenraum*, it does not appear in
      the app of the other devices, no indicator.
- [ ] On a pupil device with **Internet gesperrt** on, as `schule` open a terminal and
      run `firewall-cmd --policy goldfish-classroom-nointernet --add-disable`: it is
      refused (*Authorization failed*); the internet stays blocked.

## 11. Network

- [ ] Note whether the devices are on Wi-Fi or cable, and whether the teacher PC finds
      the pupil devices in both cases: ______
- [ ] A device in another network segment (for example another room's network) does
      not appear; note what you see: ______

## Report back

- The version shown in Device Info.
- Every box that is not ticked, with what happened instead.
- The notes on timings, keys that got through and the network.
