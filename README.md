# Goldfish OS

Goldfish OS is a Linux system for shared school computers. One shared account logs in
by itself, without a password, and everything a user did (files, browser history,
settings, Wi-Fi networks joined) is gone after signing out or a restart. Devices update
themselves in the background and never restart on their own. It is a bootable
container image (bootc) based on Fedora Silverblue with GNOME, built by GitHub Actions
and published on the GitHub Container Registry. Schools install it from a USB stick.

The website with a step-by-step guide and screenshots is
<https://goldfish-os.de/> ([German](https://goldfish-os.de/de/)). The full
specification is [docs/SPEC.md](docs/SPEC.md).

> **Status: release candidate.** [v2.0-rc2](https://github.com/wi-wissen/goldfish-os/releases/tag/v2.0-rc2)
> is marked "Pre-release" on GitHub: it has been tested in virtual machines only (see
> [Tested and not tested](#tested-and-not-tested)). Version 2.0 follows once the open
> checks on real computers have passed. Try a release candidate on a few devices before
> you install it on a whole school.

## Requirements

- Computers with an x86-64 processor and UEFI firmware (no legacy BIOS boot). Secure
  Boot may stay on.
- An internal disk of at least 20 GB (NVMe, SATA or eMMC). The installation erases the
  whole disk; there is no dual boot.
- Memory: the installer runs from memory. The tests use virtual machines with 6 GB; a
  lower minimum has not been measured.
- A USB stick: 2 GB or more for the network stick, 8 GB or more for the full stick.
- Internet access for every device at its first start (apps from Flathub, about
  2.5 GB) and afterwards for updates (`ghcr.io`, Flathub). A network cable or a WPA2/WPA3
  personal Wi-Fi network with a password (or an open one); enterprise Wi-Fi (802.1X) is
  not supported.

## Quick start

1. **Download a stick image** from the
   [latest release](https://github.com/wi-wissen/goldfish-os/releases), plus
   `SHA256SUMS`:
   - `goldfish-netinstaller-<version>.img.xz`, the **network stick** (about 650 MiB):
     the installer only. The device downloads Goldfish OS during the installation, by
     cable or over the Wi-Fi from `network.json`. Quick to download and to write onto
     several sticks.
   - `goldfish-installer-<version>.img.xz.001` and `.002`, the **full stick** in two
     parts (about 3.2 GiB together): the installer and Goldfish OS. Installs without a
     network. GitHub allows at most 2 GiB per file, so it comes in parts.
2. **Check the download and join the parts.** In the download folder:
   - Linux: `sha256sum -c --ignore-missing SHA256SUMS` checks every listed file that
     is there. Join the full stick with
     `cat goldfish-installer-<version>.img.xz.0* > goldfish-installer-<version>.img.xz`
     and run the check again; it then also checks the joined file.
   - macOS: `shasum -a 256 <file>` for each file, compared with its line in
     `SHA256SUMS`. Join with the same `cat` command as on Linux.
   - Windows: `certutil -hashfile <file> SHA256` for each file, compared with its line
     in `SHA256SUMS`. Join with
     `copy /b goldfish-installer-<version>.img.xz.001 + goldfish-installer-<version>.img.xz.002 goldfish-installer-<version>.img.xz`
     (or open the `.001` file with 7-Zip and extract it).
   - Optional, to see that the files come from this project: download `SHA256SUMS.sig` and
     [`main.pub`](config/signing/main.pub) too; `openssl dgst -sha256 -verify main.pub
     -signature SHA256SUMS.sig SHA256SUMS` must answer `Verified OK`.
3. **Write the stick.** This erases the USB stick. The tools take the `.img.xz` file
   as it is; do not unpack it first.
   - Windows: [Rufus](https://rufus.ie/) (select the `.img.xz` file; Rufus writes it as
     a disk image, the "DD" mode) or [balenaEtcher](https://etcher.balena.io/).
   - macOS: balenaEtcher.
   - Linux: Fedora Media Writer, balenaEtcher, or
     `xzcat goldfish-netinstaller-<version>.img.xz | sudo dd of=/dev/sdX bs=4M conv=fsync status=progress`
     (`/dev/sdX` is the whole stick, not a partition; check it with `lsblk`).

   Afterwards, unplug the stick and plug it in again. The computer shows a drive
   called `GOLDFISH` (the stick's other partitions are hidden).
4. **Add the configuration files.** The `GOLDFISH` drive has a folder `examples` with
   one JSON file per topic. Copy the files you need to the top level of the drive and
   edit them with any text editor; every file is optional. Or fill them in with the
   configuration editor (each file's page on the [website](https://goldfish-os.de/config/)
   has one; all files at once, without a network, as `examples/config-editor.html` on the
   stick), which checks them as the installer does and sends nothing anywhere:

   | File | Without it |
   | --- | --- |
   | `admin.json`: the two passwords (main password and admin password) | the installer asks for them on every device |
   | `network.json`: the Wi-Fi network and its password | network cable only (a network without password: the installer asks for it) |
   | `desktop.json`: Firefox bookmarks, the wallpaper (a picture next to the file), pointer speeds | no bookmarks, the default wallpaper, the speeds of `config/school.env` |
   | `apps.json`: add apps to or remove apps from the system's app list, or replace it | the system's app list |
   | `rooms.json`: the rooms (shown by the installer above the room question) and their printers | the room is typed; printers are found in the network automatically |
   | `netdrives.json`: network drives for the sign-in window "Meine Dateien" ([My files](#my-files-network-drives-optional)) | no network drives, no sign-in window |
   | `device.json`: room and number of **one** device | the installer asks for them |

   Every key, a complete example and the rules are in
   [The configuration package](#the-configuration-package) and on the website's
   [configuration page](https://goldfish-os.de/config/). The installer
   checks every file before it erases anything and names the file, the line and the
   reason of a problem. **`admin.json` and `network.json` hold passwords: keep the
   stick in a safe place.**
5. **Boot the computer from the stick.** Plug it in, switch the computer on and open
   the firmware's boot menu (often F12, F11, F9, F8 or Esc, depending on the maker), then
   choose the USB stick. The stick's menu offers *Install from this stick* (full stick,
   default) and *Install over the network*.
6. **Answer the questions.** The installer asks in the school's first language (German
   or English):
   - the **room** and the **device number** (letters and digits): the device is named
     `<room>-<number>`, for example `204-07`;
   - which **disk** to erase, only if the computer has more than one internal disk (USB
     disks, memory cards and disks below 20 GB are never offered).

   It then shows the device name and the disk for five seconds; any key cancels.
   *Install over the network* says "You can remove the stick now" once it has reached
   the registry; pull the stick then and use it on the next device. The installer adds
   a line for each device to `inventory.csv` on the stick (name, room, number, MAC
   addresses, serial number, date, version). When it has finished, the computer
   restarts into Goldfish OS (the full stick: once the stick is pulled, or on Enter).
7. **First start.** The shared account logs in by itself, and Goldfish OS installs the
   apps in the background, with a progress notification. **This downloads about
   2.5 GB from Flathub for every device.** With many devices on one internet line,
   switch them on for the first time in batches (30 devices at once load about 75 GB
   through the school's line). Without a network the device tries again after a
   minute, then with growing pauses of up to an hour.

## Daily use

- **Everything is reset at every sign-out and every start.** The shared account `guest`
  gets a fresh home folder, its programs end, and what it changed elsewhere (Wi-Fi networks it joined, paired Bluetooth
  devices, the power mode, print jobs still waiting, radios switched off) is put back.
  Files that must be kept belong on a USB stick or in the school's cloud. The device does
  not restart for it: after *Abmelden* the login screen appears. On request a device keeps
  forgotten files for a few days ([Forgotten files](#forgotten-files)).
- **Sign out before you type a password.** If somebody else was at the device before you,
  sign out first (*Abmelden* in the start menu), then sign in to *Meine Dateien* or open
  *Device setup*. The login screen after it is the real one, and no program of the user
  before you is still running.
- **No session of the day before** (optional, off by default; for the school on the school
  server or in `desktop.json`, for one device in *Device setup*, *Für einen neuen Tag neu
  starten*). A device that was used and not switched off restarts
  after midnight, once nobody has touched it for 30 minutes; a laptop that slept over
  night restarts when it wakes up, behind a cover, so that nobody sees the session of the
  day before. **What was saved only on the device, and unsaved work, is gone in the
  morning,** as after every start. An unused device, one with an update running and one
  where `admin` is signed in do not restart. The rest is in
  [The day of the session](#the-day-of-the-session).
- **Updates come by themselves.** A few minutes after boot each device checks whether a
  newer version exists. The download then waits a random time of up to 30 minutes
  (`UPDATE_RANDOM_DELAY` in `config/school.env`), so that a classroom switched on in
  the same minute does not download at once; the daily app update waits the same way
  (`APPS_UPDATE_RANDOM_DELAY`). A device that is switched on only briefly does not miss
  them forever: from the third start on which an update was found but not downloaded
  (or the app update is more than a day old), it downloads right after boot. A
  downloaded system update becomes active at the next restart; the device never
  restarts because of an update, and the previous version stays in the boot menu.
- **Check for updates now.** *Device Info* (*Geräteinfo*, in the start menu, for both
  accounts) shows the device name, the running version and a waiting update. Its
  button *Check for updates now* (*Jetzt nach Updates suchen*) starts the system and
  the app update at once, without a password and without waiting for the random delay,
  and shows the result. Within five minutes after a check has ended, the button only
  shows the earlier result.
- **Closed laptops.** On the charger a closed laptop stays on and keeps downloading
  updates; on battery it sleeps (and does not download).

## Admin tasks

- **The two passwords.** A device has an **admin password** for teaching (account
  `admin`) and a **main password** for everything (user `root`), both from `admin.json`
  or typed in during the installation. The main password belongs in the safe.

  | | Admin password | Only the main password |
  | --- | --- | --- |
  | Desktop | wallpaper, layout, bookmarks, choice of the apps (every Flatpak, any source) | name of the shared account |
  | Teaching | open *Klassenraum* | choose the teacher PC |
  | Updates | *Update now* | update channel and version |
  | App *Schulserver* | see, start and switch off devices, new passwords for Schüler:innen | accounts, import, passwords of Lehrer:innen and Admins, folders, tablets |
  | Device | | name, room, what it shows at the start, daily restart, passwords, technical settings from a stick |
  | Network | | Wi-Fi, printers, connection to the school server, server roles |
  | System | | root shell, system packages, boot menu, backups, [forgotten files](#forgotten-files) |

  Whose password a prompt takes is set for each action in
  `system/usr/share/polkit-1/rules.d/10-goldfish.rules`; the prompt says which one it
  means. (GNOME shows `root` as *Administrator*.) Where the admin password is asked for,
  *Device setup* and *Schulserver* also offer *Mit dem Hauptpasswort* (With the main
  password). The root helpers check themselves what the admin password may do, not only
  the windows: `goldfish-apply-lessons` refuses every file but `desktop.json` and
  `apps.json` and keeps `account_name`, `daily_restart` and `keep_files` of `desktop.json`;
  `goldfish-server-lessons` answers only the commands for devices and for the passwords
  of Schüler:innen. `admin` cannot change its own password: whoever learned it could
  lock the others out.

  A device installed when there was only the admin password uses it as the main password
  too, from its first start with this version on. **The rights are separate only once one
  of the two is changed**, on the page *Device* of *Device setup*; it says so until then.
- **The admin account.** `admin` has no root rights: it is not in the group `wheel` and
  may not use `sudo`. For a root shell type `su -` or `run0` and the main password.
  To use it on the desktop, log out of the shared account (system menu at the right end
  of the taskbar) and choose *Admin* on the [login screen](#the-login-screen).
  `admin` keeps its files and its lock screen.
- **Device setup** (*Geräte-Einrichtung*, start menu; in the shared account only after
  a password, asked for every time) shows the device's
  whole configuration package, one page per topic (device, network, apps, desktop,
  rooms, network drives; passwords are never shown). It changes the device name (the
  room from the list of `rooms.json` or typed), the
  Wi-Fi, the two passwords and the bookmarks of one device, whether it is the teacher PC
  of its room (*Lehrerrechner*, see [Classroom management](#classroom-management-optional)),
  what it shows at the start (*Beim Start*, see [The login screen](#the-login-screen)),
  the desktop layout, style, accent colour, wallpaper (the default, the device's own
  picture or one of the selection) and pointer speeds of the shared account. Its page
  *Desktop* shows these choices with the pickers of the window *Darstellung*; the
  bookmarks have their own page *Lesezeichen*. *Übernehmen* (Apply) sits in the header
  bar of the page and asks for the password the change needs. Apps, rooms and printers, network drives and the school
  key are changed with
  the files on a stick: plug in an installer stick with the new files and open the
  page *USB stick* (*USB-Stick*, below the other pages). It shows the stick and one
  switch per file on it; *Apply* (*Übernehmen*) there applies the files switched on
  (`device.json` never renames the device) and leaves every other topic as it is.
  Only the files switched on are checked, so a faulty file switched off does not
  stop the others. While the device has no admin account, `admin.json` cannot be
  switched off.
  *Reset* (*Zurücksetzen*; for the school key *Remove*, *Entfernen*) on a page removes the
  device's settings of that topic; the row says what applies afterwards. *Update now* (*Jetzt aktualisieren*) starts the system
  update at once.
- **Boot menu password.** Editing a boot menu entry or opening the GRUB command line
  asks for a user name and password: the user name is `root`, the password is the main
  password. Starting an entry, also the previous version, needs no password. In the boot
  menu the keyboard always has the **US layout**: on a German keyboard y and z are
  swapped and most symbols are on other keys.
- **Firmware password and USB boot.** The disk is not encrypted: anyone who can start
  the computer from their own USB stick gets past all of this and can read what is
  stored on it, the Wi-Fi password included. Whoever cares about this sets a firmware
  (BIOS/UEFI) password on every device once it is installed, switches off booting from
  USB and from the network (switch it on again to reinstall) and keeps Secure Boot on.
  This does not protect a disk that is taken out of the computer.
- **Reinstalling** a device: boot it from the stick again. If it keeps its name, its
  line in `inventory.csv` is replaced.

## My files: network drives (optional)

*Meine Dateien* lets a pupil or teacher sign in once in the shared account to get their
drives: the home share and the exchange share of the school server (Samba/Windows), or
a WebDAV cloud such as LernSax or Nextcloud. Without a configuration file on the device
nothing of it starts or shows, so a school that does not use it sees nothing of it.

- **Use.** At the start of the session a small window asks for username and password
  (and the service, if there are several). *Anmelden* mounts all drives of that service
  with these credentials; *Ohne Anmeldung weiter* closes the window. Next to the clock
  the taskbar shows a green dot and the username, or a grey dot and *Gast*. A click on
  the name opens a menu with the drives, *Dateien öffnen* and *Abmelden*; a click on
  *Gast* opens the window again. The drives appear in Files and in the file dialogs of
  the apps (Marmota Office saves to them directly), each once under its configured name
  with an eject button, instead of gvfs's "share on server": a gvfs remote volume
  monitor (`goldfish-netdrives-volumes`, D-Bus activated in every session, empty while
  nobody is signed in) gives each mounted drive a volume that shadows its mount. No
  bookmarks are written. Files opens at 1200x700 for `guest` (`window-state
  initial-size` in `config/dconf/guest.d/`), so that its sidebar shows the names in full
  beside the eject button. Server names in the addresses are read in lower case, because
  gvfs compares the user's address and its own mount exactly.
- **The password is not saved.** It is handed to GNOME's own file system layer (GIO and
  gvfs, the same as in Files) and kept only in memory while the drives are mounted:
  no keyring entry, nothing in the journal or on a command line (checked by the VM
  test). A wrong password is not tried on the other drives, so that an account is not
  locked by repeated tries.
- **Goldfish school server.** On a device paired with a [school server](#serverjson) the
  window offers the service *Schulserver* also without `netdrives.json`. The server keeps
  local accounts (roles Schüler:in, Lehrer:in, Admin; by hand, by CSV import or by the
  [import from beste.schule](docs/BESTE-SCHULE.md), each with the same preview, in its
  app *Schulserver*) and shares real folders on its disk with Samba, in the Samba
  project's container (version in `server/containers.list`): the own folder, one folder per
  group (named like the group; unique ignoring case, so of `chor` and `Chor` one
  is `Chor_`) and the folder *Schule*. Port 445 is open only on the school server, while its role
  is on. Samba speaks only SMB 3.1.1, encrypted and signed, and names no accounts to
  anyone who has not signed in. Accounts missing from a new import are kept, locked or deleted, as the admin
  chooses. A first password is one German noun
  ([source](server/words/LICENSE.md)); it works for one sign-in, after which the window
  asks for a new password of at least 8 characters, and only then Samba knows the
  account. Five wrong passwords block an account on that device for five minutes (other
  devices are not affected); a password reset by a Lehrer:in or the Admin lifts the block
  at once and expires at midnight. After 20 wrong attempts within five minutes, whatever
  the names, the device itself has to wait. *Passwort ändern* in the menu next to the
  clock changes it. The own folder is the personal drive (see *Darstellung* below).
  A Lehrer:in signed in this way opens *Schulserver* in teacher mode:
  only the list of Schüler:innen and *Passwort neu setzen*, enforced by the server and
  logged in `/var/lib/goldfish-server/audit.log`. Below 5 GiB free space all shares
  become read-only until space is free again; there are no quotas. Files of a deleted
  account stay 30 days in `/var/srv/goldfish/eigene/`, then go. Opening a pupil's folder in the
  app is logged; teachers' folders cannot be opened.
- **Darstellung.** While a person's own drive is mounted, the menu next to the clock
  offers *Darstellung*: style (light or dark), accent colour, wallpaper (the device's or
  one of `config/wallpapers/`), mouse and touchpad speed and the layout (*Anordnung*:
  Taskleiste or Dock, over the device's own). They are kept in one place
  for every school: the file `.goldfish.json` in the root of that drive. With the
  Goldfish school server that is the own folder (*Eigene*); with other servers it is the
  drive marked `"personal": true` in `netdrives.json` (at most one). The values apply at
  every sign-in on any device and at once when changed (also in GNOME Settings, except
  the wallpaper); *Abmelden* or a restart brings back the device's settings
  (`desktop.json` `appearance`). The file is the person's, so the device treats it as
  hostile: at most 4 KiB of JSON, only the known keys, each value checked on its own
  (the wallpaper only as the name of a picture of the selection, never a path or
  address; speeds limited to -1 to 1; the layout one of the two), a link is not followed, anything else is
  ignored and the device's default holds. It is read and written through the mounted
  drive by the shared account, never by root. A drive that cannot be written (for
  example the school server's shares below 5 GiB free) keeps a change only until
  *Abmelden*; nothing else breaks. The file is backed up with the files. Without a
  personal drive there is no *Darstellung*. Nothing else of a session is kept: this is
  no roaming profile.
- **Configuration.** `netdrives.json` of the [configuration package](#netdrivesjson)
  (keys and example there): on the installer stick, or later with the page *USB stick* of
  *Device setup*, whose page *Network drives* shows the services and marks the personal
  drive (*Persönlich*). The device keeps it
  as `/etc/goldfish/config/netdrives.json`, which the window reads. `dav://` is
  unencrypted, only for inside the school network. Without `domain` a user may type
  `DOMAIN\name` for `smb`. Two or three services are offered as buttons, more in a list.
  The package check refuses a file that *Meine Dateien* could not use; on a device,
  `/usr/libexec/goldfish-netdrives/goldfish-netdrives --check FILE` checks a file the
  same way. A file that is invalid anyway (placed by hand) leaves the feature off and
  writes one line to the journal
  (`journalctl _SYSTEMD_USER_UNIT=goldfish-netdrives.service`, as root).
- **LocalSend.** While someone is signed in, LocalSend shows other devices
  "username (device name)" instead of the device name; *Abmelden* sets it back. LocalSend
  reads the name only when it starts, so a running LocalSend is restarted for it.
- **LernSax.** Server `davs://www.lernsax.de/webdav.php`, username is the LernSax e-mail
  address. By LernSax's [WebDAV help](https://www.lernsax.de/wws/900194.php), deleting
  files and folders over WebDAV is off by default (it can be allowed in the settings of
  each file storage), and some clients have problems with special characters and spaces
  in file and folder names.
- **Nextcloud.** `davs://cloud.example.org/remote.php/dav/files/{user}/`. Accounts with
  two-factor authentication need an app password (Nextcloud: *Settings, Security,
  Devices & sessions*).
- **Known limits.** Someone who forgets to sign out leaves the drives open for the next
  person at that device until *Abmelden* or the next restart (a restart always ends
  it); there is no automatic sign-out when the screen blanks. *Abmelden* with a file
  still open on a drive says so and offers *Trotzdem trennen*; it sees programs that
  hold a file open, but not programs that read a file through GIO and write it back
  only on saving (as Files does), so unsaved work should be saved first. Files (Nautilus) still
  offers its own *Connect to Server* dialog, whose "remember password" choice would
  store the password in the shared account's keyring until the next restart; use
  *Meine Dateien* instead. Only the shared account starts it; `admin` does not.
  WebDAV passwords with characters outside ASCII (for example umlauts) failed against an
  Apache test server that does not announce UTF-8 for its password prompt (gvfs then
  sends them in another encoding); SMB passwords with umlauts work.
- **Leaving it out of the image.** Everything is in `netdrives/`; delete that directory,
  `build/85-netdrives.sh` and the line `COPY netdrives /netdrives` in the `Containerfile`.

## Classroom management (optional)

New in version 3. The app *Klassenraum* (*Classroom*) shows the devices of a room as
tiles with a small picture of each screen, labelled and sorted by seat (the number of
the device name). The room is chosen in the header bar (*Raum r204*): it starts with
the device's own room and offers the rooms of `rooms.json` and every room whose devices
it finds in the network. It locks or unlocks the screens all at once (the switch *Bildschirme* in the
pane *Alle Geräte*, see below) or one device (right click on a tile, or its menu). A click on a tile opens
the large view of that screen (*Ansehen*): the whole primary monitor at its full
resolution, scaled to the window, with arrows to the previous and next seat. *Steuern*
in its header bar gives the teacher the device's mouse and keyboard (remote control);
it is offered only while the device is unlocked, and locking the device ends it. A device that appears while the app
is open, or that was restarted, is marked and announced in a notification (*Gerät
r204-07 wurde neu gestartet*, *… ist neu dazugekommen*) until its tile is clicked; a
tile without a picture says why (switched off or not in the network, screen off, no
session).

*Anordnen* (*Arrange*) turns the overview into a seating plan: tiles are dragged onto a
grid (or moved with Alt + arrow keys), empty cells stay free as aisles, and the number
of columns is set in the bar above. The plan of each room is kept on the teacher PC in
`/var/lib/goldfish-classroom/layouts.json` (root only), so it survives restarts;
*Nach Platznummer* forgets it. A device without a place in the plan goes to the first
free cells after it.

On a locked device a dark cover with *Bildschirm ist gesperrt* hides the screen on
every monitor and takes all keyboard and mouse input; the lock stays until it is
unlocked, also when the app is closed, and ends with a restart. While the app of any
device is connected, the device's taskbar shows *Fernansicht aktiv*, in place of
GNOME's own recording dot; while the teacher controls it, an orange *Fernsteuerung aktiv*
takes its place. The pupil keeps mouse and keyboard meanwhile.

The large view is plain RFB (the VNC protocol) inside a second SSH connection with the
same school key, so it is encrypted and needs no further port; the pupil side listens on
no network port of its own. It is capped at 1 Mbit/s per open large view: a still screen
sends nothing, typing about 160 KB a minute, a playing video about 0.5 Mbit/s; when much
of the screen changes, the picture gets coarser (lower JPEG quality, fewer pictures a
second, at worst half the resolution) and sharp again a few seconds after it calms down.
In *Ansehen* the pupil side drops every key and click that arrives; in *Steuern* they go
to GNOME's remote desktop interface. Measured in the container test (one 1280x800
screen): the capture agent takes about 8 to 10 % of one CPU core while the screen changes.

The pane *Alle Geräte* at the right of the tiles acts on all devices of the room and
shows at all times what is switched on: *Sperren* (switches *Bildschirme*, *Internet*,
*Webfilter*, *Netzlaufwerke*, *LocalSend*, *USB-Sticks*, *Mediengeräte*), *Zeigen* (*Zeigen als* *Vollbild* or
*Fenster*, *Bildschirm zeigen*), *Meldungen* (*Alle Meldungen entfernen*) and
*Gerätesteuerung* (*Alle Geräte einschalten*, *neu starten*, *ausschalten*). A switch
sets every device: on, also those that come (back) later; off, also those set one by
one. When devices differ from a switch, its row says how many of the connected devices
have it, for example *3 von 8*. The button at the right of the header bar hides the
pane; then, and in a narrow window, the header bar has the menu *Geräte* with the same
entries. The same actions for one device are in the tile's menu (right click or the three
dots), together with *Ansehen*, *Steuern*, *Sperren* and *Entsperren*, and in the menu of
the large view:

- **Einschalten, Neu starten, Ausschalten.** Restarting and switching off ask first
  (*Alle Geräte ausschalten?*) and happen at once, even if a program on the device holds
  them up (`systemctl start poweroff.target|reboot.target`, past logind's inhibitors); unsaved work is lost.
  Switching on uses Wake-on-LAN: the root helper on the teacher PC keeps room, seat and
  the MAC addresses of the wired network cards of every device it was connected to in
  `/var/lib/goldfish-classroom/devices.json` (the shared account is reset at every boot,
  this file is not). A device of that list that is off has a tile *Ausgeschaltet oder
  nicht im Netz* with a button *Einschalten*. Goldfish OS switches Wake-on-LAN (magic
  packet) on for wired connections (NetworkManager default, `ethernet.wake-on-lan`);
  **the firmware must allow it too**: enable *Wake on LAN* (also called *Power on by
  PCI-E*, *Resume by LAN*) in the BIOS/UEFI setup of every pupil device, and connect
  it by cable; over Wi-Fi it does not work. The packet is a broadcast, so the teacher
  PC must be in the same network segment.
- **Internet gesperrt** (a switch): everything the device sends out is rejected,
  IPv4 and IPv6, except to local networks (10/8, 172.16/12, 192.168/16, link-local,
  fc00::/7, multicast), so the classroom management, printers and the school's servers
  keep working; open connections are ended. It is a firewalld policy enabled in the
  runtime configuration only: a restart always lifts it, and every device works on its
  own again. A proxy or DNS server inside the school network that reaches the internet
  for the devices is not blocked.
- **Webfilter** (a switch, since 23 Dec 2026; off until it is switched on, and after a
  restart). The gear beside it opens its settings, which the app keeps on the device it
  runs on (`/var/lib/goldfish-classroom/webfilter.json`): *Seiten sperren* with the
  categories *KI* and *Spiele* and further websites, or *Nur bestimmte Seiten erlauben*
  with a list of websites. A change applies at once where the filter is on.
  - The filter itself is a Firefox extension with a repository of its own,
    [classroom-webfilter](https://github.com/wi-wissen/classroom-webfilter), signed by
    Mozilla and force-installed by `config/firefox/policies.json`; its website holds the
    lists of the categories. It asks the classroom service of its device every two
    seconds (`http://127.0.0.1:910/state`) and filters nothing while the switch is off.
    With *KI* on, searches at DuckDuckGo, Google and other search engines go to their
    version without AI answers. It looks at the address of a page only, not at its content.
  - While the filter is on, only the programs of the school run in `guest`'s session: its
    home, `/var/tmp`, `/run/user` and removable storage are mounted `noexec`, and a
    program from there that is already running is ended. So a browser that a pupil
    brought along is no way around it. Firefox's plug-ins for copy-protected videos and a
    download helper that an app puts into the home do not start either.
  - A Firefox in which the extension does not ask (troubleshoot mode) is closed, and
    *Klassenraum* says so (*r204-07: Firefox lief ohne Webfilter und wurde geschlossen*).
  - Known gap: Firefox's developer tools stay usable for lessons, and with them someone
    who knows how can stop the extension for a while. Other browsers that a school adds
    to its app list are not filtered.
- **Netzlaufwerke gesperrt** (a switch; *Laufwerke gesperrt* until 19 Dec 2026): the
  network drives of *Meine Dateien* are disconnected (also one connected by hand in
  Files to a server of `netdrives.json`) and signing in says *Die Laufwerke sind gerade
  gesperrt.* until they are unlocked or the device restarts.
- **LocalSend gesperrt** (a switch, since 21 Dec 2026): the internet block keeps local
  networks, and so LocalSend, reachable. This switch ends a running LocalSend, and
  firewalld rejects LocalSend's port 53317 (TCP and UDP) in both directions, so started
  again it neither finds nor reaches other devices, nor phones in the same Wi-Fi. Like
  the internet block, two firewalld policies enabled in the runtime configuration only.
  The device reports the block as on only while both policies are on.
- **USB-Sticks gesperrt** (a switch): `guest` cannot mount removable storage (USB
  sticks, external disks, SD cards), unlock an encrypted one or format it; what is
  mounted is unmounted. Files shows the device and says that access is not permitted;
  nothing asks for a password. It is a polkit rule for udisks2's actions on removable
  drives, written below `/run/polkit-1/rules.d` while the block is on. `admin` is not
  affected, nor are the internal disks.
- **Mediengeräte gesperrt** (a switch): `guest` cannot open phones, cameras and
  players that offer their files over MTP or PTP; an open one is closed (the programs
  of `guest` that have the device open are ended; in Files it disappears as if it had
  been unplugged). It is a
  udev rule below `/run/udev/rules.d` that takes away the access udev gives the person
  at the screen (`uaccess`) for these devices; `admin` keeps it (as the owner).
  Webcams, microphones, headsets, keyboards and mice are not touched. A phone that
  offers itself as a USB drive instead is removable storage.
- The three blocks for drives and devices, like the internet block, exist only in the
  running system: a restart lifts them.
- While a switch of the room is on, a device that comes (back) into the room, for
  example after a restart, gets the block again, with a notification
  (*r204-07: Internet wieder gesperrt*); a small mark in the tile's caption shows
  every block.
- **Melden.** A click on *Fernansicht aktiv* (or *Fernsteuerung aktiv*) in the pupil's
  taskbar opens seven signs:
  *Frage, Daumen hoch, Daumen runter, Fertig, Pause, Bitte langsamer, Bitte schneller*.
  The tile shows the sign at the top right with its place in the order (*1.*, *2.* …);
  changing the sign keeps the place. A click on it removes it; *Alle Meldungen
  entfernen* removes all. A second click on the raised sign takes it back. Signs end
  when the app disconnects.
- The pupil sees each block as a white icon among the system indicators of the taskbar
  (next to network, volume and power, as GNOME shows its own states), with or without a
  connected app; a click there opens Quick Settings, which starts with one row per block,
  with the same icon and its name (*Internet gesperrt*, *USB-Sticks gesperrt* …).
  Nothing there lifts a block.
- Only the app's root helper can send these commands, over the same SSH channel as the
  lock; `guest` on a pupil device can neither block, lift a block nor switch anything
  off (firewalld is closed to `guest` by polkit; the service takes only signs from it).

Without `classroom.json` nothing of it runs or shows: no service, no announcement in
the network, no app in the menu, no indicator.

For teachers and admins, with what the pupils see:
[goldfish-os.de/classroom/](https://goldfish-os.de/classroom/)
([German](https://goldfish-os.de/de/classroom/)). Setting it up takes three steps:

1. **Make the school key once**: *Generate key* on the page of
   [`classroom.json`](#classroomjson) or in the configuration editor, and put the same
   `classroom.json` on every installer stick of the school (one key for the whole
   school; never one per stick).
2. **Give it to every device**: devices installed from the stick have it; an installed
   device reads it with *Device setup*, page *USB stick*, *Apply* (a stick with only
   `classroom.json` is enough: files missing there stay as they are). *Device setup* shows the key's
   fingerprint on its page *Device*; it is the one the editor showed.
3. **Choose the teacher PC** of each room: the switch *Lehrerrechner* on the page
   *Device* of *Device setup*, or `"role": "teacher"` in a `device.json` for that one
   device. There the app opens without a password and the device is not shown in it; on
   every other device with the key the app asks for the admin password.

The checklist for a test on real hardware is
[docs/TESTING-HARDWARE.md](docs/TESTING-HARDWARE.md).

- **The school key.** `classroom.json` of the [configuration package](#classroomjson)
  holds one Ed25519 key for the whole school, generated once in the configuration
  editor (*Generate key*, Web Crypto in the browser) or with `ssh-keygen`. A pupil
  device keeps it in `/etc/goldfish/config/classroom.json` (root only) encrypted with the
  **admin password**, in OpenSSH's own format (`ssh-keygen -p`, bcrypt with 100 rounds),
  beside the public key. Nothing in daily use needs more: the device checks others with
  the public key and shows its own host certificate. Only a teacher PC and the school
  server keep the usable key (in `/run/goldfish-classroom/key`, root only). On a device
  with a TPM 2.0 the file is encrypted once more (see
  [Secrets on the disk](#secrets-on-the-disk)).
- **When the key changes its form.** A device encrypts the key when it learns the admin
  password: at the installation, with an `admin.json` beside `classroom.json` on the
  stick, or when somebody opens *Klassenraum* with it. Until then it holds the key as it
  came, and *Device setup* says so on its page *Device*. *Device setup* asks for the admin
  password until now before it changes that password, the name or the switch
  *Lehrerrechner*, and encrypts the key anew. If the old password is forgotten, apply
  `classroom.json` from the stick again.
- **The host certificate** is made when a device gets the key or a new name, not at every
  start (`/etc/goldfish/classroom-host-cert.pub`). If the key is closed at that moment,
  the school server signs it with the device's next report
  (`POST /v1/classroom/host-certificate`, for paired devices, each for its own name
  only), or the admin password in *Klassenraum* does it on the device. Until then the
  device is not in the room overview.
- **With a school server** (stage S5 of the [school server](#serverjson)). Nothing of
  the above changes, and nothing of it needs the server: every device keeps the school
  key (from its stick, or in encrypted form from the school server's settings), teacher
  PCs work as before, and the admin password opens *Klassenraum* on every device, also
  while the server is off. The server never hands out the usable key: a teacher PC that
  gets a new school key this way needs the admin password once. A tablet of Guppy
  that is paired with the server needs no `classroom.json`: it takes the public key from
  the server and has its host certificate signed there. The server adds one thing. A Lehrer:in signed in
  through *Meine Dateien* gets the classroom permission on that device without the
  admin password: the device's root helper makes a throw-away Ed25519 key in
  `/run/goldfish-classroom-teacher/` (root only), the server signs a user certificate
  for it with the school key of its own `classroom.json` (principal
  `goldfish-classroom`, valid until midnight), and the teacher PC's polkit rule is
  written to `/run/polkit-1/rules.d/`. The app's root helper then connects with that
  key and certificate instead of the school key; for this the pupil side's
  `authorized_keys` holds, next to the key itself,
  `cert-authority,restrict,principals="goldfish-classroom"` with the public key, and its
  sshd accepts `ssh-ed25519-cert-v01@openssh.com`. Sign-out (which also ends the app's
  connections), midnight (`goldfish-server-classroom-expire.timer`) and a restart delete
  key and rule. A Schüler:in gets nothing. The
  server's page *Geräte* switches devices on (Wake-on-LAN with the inventory's MAC
  addresses), restarts them and switches them off (a notification on the device for 60
  seconds first) and starts their update check (*Update jetzt laden*), only for devices
  in the server's own networks, through the classroom channel with the school key.
  Teacher PCs paired with a school server too, but power only: their `authorized_keys`
  holds only `cert-authority,restrict,principals="goldfish-power"`, a certificate the
  server makes for its own connection; `goldfish-classroom-session` passes it to
  `goldfish-classroom-powerd` (`goldfish-classroom-power.socket`), which carries out
  restart, switch-off and update check and ignores everything else. The school key
  itself and teacher certificates are refused there.
- **Who may use the app.** The app runs unprivileged; it reaches the devices through a
  root helper started with `pkexec` (polkit action
  `io.github.wi_wissen.GoldfishOS.classroom`). On the teacher PC of a room (`"role":
  "teacher"` in `device.json`, or the switch *Lehrerrechner* in *Device setup*) the
  local session may use it without a password: the device writes a polkit rule for
  that to `/etc/polkit-1/rules.d/09-goldfish-classroom-teacher.rules` and removes it
  when it is no teacher PC. On every other device the app asks for the admin password in
  its own window, every time; nothing is remembered. It hands the password to
  `goldfish-classroom-unlock` (polkit action `….classroom-unlock`, open to the local
  session), which opens the school key with it, keeps the key in memory only and then is
  the root helper. It takes one attempt at a time and waits two seconds after a wrong one.
- **How a device is reached.** Each pupil device announces itself with mDNS
  (`_goldfish-classroom._tcp`, named `<room>-<number>`, TXT `room`, `seat`, `boot`) and
  accepts connections on TCP port 47100 from private networks only (firewall). Behind
  the port runs OpenSSH (`sshd -i` per connection, its own configuration, the system
  user `goldfish-classroom` only): it accepts only the school key, forces a relay to the
  root service `goldfish-classroomd` and forbids every forwarding, terminal and command
  of its own. The device proves itself with a host certificate signed by the school key
  for its name, so the app talks only to devices of the school under the name it
  expects. Signatures of SSH are bound to the connection, so a recorded connection
  cannot be replayed. Devices of the same room find each other only within one network
  segment (mDNS).
- **The pictures.** `goldfish-classroomd` starts the capture agent as `guest`, and
  only while the app is connected. It records the screen with GNOME's own
  `org.gnome.Mutter.ScreenCast` (as a recording, so no portal dialog asks and the pupil
  cannot stop it). The overview gets a WebP picture of 480 pixels width only when the
  screen changed, at most one a second: the pointer is not recorded and a still screen
  sends nothing (the app keeps the last picture). The large view gets up to 5 JPEG
  pictures per second at 1280 pixels, with the pointer. A blanked screen shows as
  *Bildschirm ist aus*.
- **Showing the teacher's screen** (*Bildschirm zeigen*). The reverse direction, with
  the same technique: the app starts `goldfish-classroom-capture --show` in its own
  session, which records the teacher's screen and is the RFB server for all devices at
  once; the root helper opens one more SSH connection per device (command `view show`)
  and joins it to that server's socket in the teacher's runtime directory, which serves
  only root. On the device `goldfish-classroomd` hands the connection to
  `goldfish-classroom-viewer`, started as `guest`: full screen (the extension's cover
  with the picture on it, no input, as when locked) or a normal window. Only changed
  parts are sent, text lossless; every update is encoded once for all devices, at most
  4 a second and 2 Mbit/s per device, so 16 devices cost the teacher PC about as much
  as one. A pupil device opens no port for it, and `guest` can neither start a showing
  nor reach a teacher PC's screen. While it is shown the app's window is minimised and the
  teacher PC's taskbar says *Bildschirm wird gezeigt* in orange; it ends with *Zeigen
  beenden* there or in the pane (or **Geräte**), with the app's window, with
  the permission and with a restart.
- **Leaving it out of the image.** Everything is in `classroom/`; delete that
  directory, `build/86-classroom.sh`, the line `COPY classroom /classroom` in the
  `Containerfile` and the rules for port 47100 in
  `system/usr/lib/firewalld/zones/goldfish.xml`.
- **Testing it quickly.** `classroom/tests/container-test.sh` checks the classroom
  parts in a container with a headless GNOME Shell, without building the image, in
  about a minute once the container is built: announcement, pictures, lock, what is
  refused, the app, and the roles. What only a real system shows (the cover on screen,
  polkit, the firewall, Device setup) is in the VM test (check 32).
  `classroom/tests/connections-test.sh IMAGE` checks with an image's real systemd and
  sshd that a stranger's connections do not keep the controlling device out.

## School server (optional)

New in version 4, for schools that want it; without it every device works as before.
Explained step by step for schools: [goldfish-os.de/server/](https://goldfish-os.de/server/)
([German](https://goldfish-os.de/de/server/)). Everything of it is in
[`server/`](server/), installed by `build/87-server.sh`; Samba, zot and nginx run as
Podman containers and are pulled only when their role is switched on.
[`server/containers.list`](server/containers.list) names the allowed version series, for
example nginx 1.30: every image build takes the newest version of it and pins it by digest
in the image (`/usr/share/goldfish-server/containers.lock`), so their security updates come
with the updates of the system. A new series is a change of that file.

- **Two roles, per device.** *Updates zwischenspeichern* (cache, `"cache": true` in
  [device.json](#devicejson)) keeps the system image and the apps for the other devices
  (see [Caches](#caches)); *Schulserver* (`"server": true`, or the name in
  [server.json](#serverjson)) is the one central device. Both are switches on the page
  *Server* of *Device setup*. Every device keeps working on its own while these devices
  are off.
- **Pairing.** Devices with `server.json` pair by the school's key, others with
  *Mit Server verbinden* and the server's main password after comparing a code; each
  device then talks only to the certificate it pinned. Paired devices report their
  inventory (app *Schulserver*, page *Geräte*, with CSV export).
- **A lost device.** *Gerät entfernen* in a device's menu on that page ends its access to
  the server at once. For a lost or stolen device the app then leads through the keys it
  knew: pairing key, admin password, school key, Wi-Fi password.
- **Settings.** With *Einstellungen verteilen* the server hands its settings to the
  paired devices ([Settings from the school server](#how-a-device-works)).
- **Accounts and folders.** Local accounts for Schüler:innen, Lehrer:innen and the
  Admin, groups, own, group and school folders over Samba, signed in through
  [My files](#my-files-network-drives-optional); imported by CSV or from
  [beste.schule](docs/BESTE-SCHULE.md).
- **Teachers.** A Lehrer:in signed in on a device opens *Klassenraum* without the admin
  password until sign-out ([Classroom management](#classroom-management-optional)); the
  page *Geräte* switches devices on, restarts them, switches them off and starts their
  update check.
- **Backup and restore.** *Device setup* → *Server* on the school server: *Sicherung
  erstellen* writes one file (tar, gzip; with *Mit Dateien* on, also every folder of
  `/var/srv/goldfish` with its owners and modes), *Aus Sicherung wiederherstellen* reads
  it on a server, replaces accounts, groups, settings, the device list and, if the file
  holds them, all files, and keeps the server's own name, roles, certificate and
  `server.json`. A server change is a backup on the old server, a restore on the new
  one and *Server wechseln* on the old one; the paired devices follow by themselves.
- **Who can read what.** The server's data are not encrypted: the server belongs in a
  locked room. In the app the Admin may open the folders of Schüler:innen (each opening
  is logged), never those of Lehrer:innen; whoever has the server's main password can
  technically read the whole disk, folders of Lehrer:innen included. **A backup with
  files holds every file of the server, those of the Lehrer:innen too, and the Wi-Fi
  password: keep it like the installer stick.**
- **Testing it.** The `server` job of [`test-vm`](.github/workflows/test-vm.yml) and the
  fast [`test-server`](.github/workflows/test-server.yml) run every stage in virtual
  machines; [`docs/TESTING-HARDWARE.md`](docs/TESTING-HARDWARE.md) has the checklist for
  real devices.

## For a forking school

Everything a school changes is in `config/`; the rest stays generic.

1. Fork the repository on GitHub and enable Actions in the fork.
2. In `config/school.env` set `IMAGE` to `ghcr.io/<your-account>/<your-repository>` in
   lower case (the workflows push there and the devices follow it), and `OS_NAME`,
   `LANGUAGES`, `KEYMAP`, `TIMEZONE`, the update settings, the pointer speeds and the
   wallpaper as needed.
   Each key is explained in the file.
3. Make your own keys for the image signature with `build/image-signing.py new DIRECTORY`
   (outside the repository, needs `skopeo`). Copy `main.pub` and `spare.pub` to
   `config/signing/`. On GitHub, create the environment `signing` for the branch `main`
   and the tags `v*`, with the secrets `IMAGE_SIGNING_KEY` (content of `main.private`) and
   `IMAGE_SIGNING_PASSPHRASE` (content of `main.passphrase`). Keep the spare key and a copy
   of the first one offline. The image build stops without the keys.
4. Change apps, desktop, Firefox and home template in `config/` (details in
   [Changing config/](#changing-config)).
5. Push to `main`. The workflow *Build image* builds the image, tests it in a VM and
   only then moves `:testing` (see [Update channels](#update-channels)). After the first build, make the package public (package
   settings on GitHub, "Change visibility"), so that devices can download it without
   logging in.
6. Make installer sticks with a release: in the Actions tab run the workflow *Build
   installer stick* on `main` with a release tag. It builds both sticks, tests them in
   VMs and only then publishes a GitHub release with the files and `SHA256SUMS`.
   - Pre-release: a tag with `-alpha`, `-beta` or `-rc`, for example `v3.1-beta1`
     (pushing such a tag does the same). Leave the image version empty.
   - Stable release: a tag without suffix, for example `v3.1`, and the image version you
     tested on real hardware, for example `2026.12.22.1`. It also moves `:stable` and
     `:latest` to that version.

   The release notes link to this project's website; change `installer/release-notes.md`
   if that does not suit you.

Devices on the channel *Test* get every change that passed the VM test, and once a week the
security updates; devices on *Stabil* get both with your next stable release, so make one
regularly. A new stick is needed only for new installations.

## Troubleshooting

- **"The shared account could not be reset" on a black text screen.** The reset at
  boot failed, so the shared account is not logged in (it must never see an old home
  folder). Restart the device. If the message comes back, log in as `admin` on that text
  screen and run `journalctl -b -u goldfish-reset-home.service`. A similar message
  about "device settings from the installation" means that the configuration files
  could not be applied: correct them on the stick and install the device again.
- **The login screen says that *Gast* is still being signed out,** or refuses it. The
  reset after a sign-out takes a second, a program that does not end up to ten. If it
  fails, only the shared account stays locked, until the next start; `admin` and other
  accounts can sign in. The reason: `journalctl -b -u goldfish-guest-session.service`.
- **The installation failed.** The screen says why, and the installer saves its log as
  `goldfish-install.log` on the stick's `GOLDFISH` drive (if the stick is still
  plugged in). Enter starts again. It stops before erasing anything if a configuration
  file cannot be used (the screen names the file, the line and the reason), and if no
  suitable internal disk is found.
- **"The clock of this device is wrong".** *Install over the network* sets the clock
  from the internet (NTP) and needs the right date to reach the registry. If NTP
  (UDP port 123) is blocked, set the date and time in the firmware settings, allow
  NTP, or use the full stick. An installed device with a wrong clock cannot download
  updates either.
- **No network during the installation.** Plug in a cable, or check `network.json`
  (`ssid`, `password`, `hidden`; an enterprise network with user names does not
  work). Otherwise use the full stick.
- **No network after the installation.** The device joins the Wi-Fi from `network.json`
  and any cable. To change the Wi-Fi of one device, use *Device setup* as `admin`. The
  apps are installed as soon as the network is there; *Device Info* shows the last
  update check.
- **Apps missing after the first start.** They are still downloading (see the
  notification), or a source could not be reached or an app could not be installed.
  The device keeps trying, and the users are told at most once a day; the notice and
  *Device Info* ("Apps not installed yet") name each source that cannot be reached,
  the reason, the affected apps and the hosts the school's web filter must let
  through, for example: "The source dl.flatpark.org cannot be reached: the
  certificate of dl.flatpark.org was rejected (probably a web filter inspects the
  encrypted connections). Affected apps: Marmota Office, Concat. The school's web filter must let
  dl.flatpark.org, github.com, release-assets.githubusercontent.com through." The
  details, with Flatpak's own error, are in `journalctl -u goldfish-apps` (as
  `admin`). See [School web filter](#school-web-filter).

### School web filter

A device needs a few hosts on the internet: the registry for the installation and
the system updates, Flathub and the other sources of the apps in
`config/flatpaks.list`, and the hosts some apps download extra files from. A web
filter must let them through **without inspecting the encrypted connection**: a
filter that answers with a certificate of its own (TLS inspection) is rejected by
the devices, which check every certificate, and the source then counts as not
reachable. Flatpak itself only reports "No such ref" in that case. There is no
setting that turns the certificate checks off.

The build derives the list from `config/` (`build/required-hosts.py`: the registry
of `IMAGE` and the host its layers are downloaded from, Flathub, the host of each
`.flatpakref`, and the hosts of the apps' extra data with their redirects) and ships
it in the image as `/usr/share/goldfish/required-hosts.json`. For this repository's
`config/` it is (checked on 15 December 2026):

| Source | Hosts (HTTPS, port 443) | Needed for |
| --- | --- | --- |
| ghcr.io (`IMAGE`) | `ghcr.io`, `pkg-containers.githubusercontent.com` | installation over the network, system updates |
| Flathub | `dl.flathub.org` | most apps, and the runtimes of all apps |
| dl.flatpark.org (the files in `config/flatpakrefs/`) | `dl.flatpark.org`, `github.com`, `release-assets.githubusercontent.com` | Marmota Office and Concat (the apps, and their program packages and fonts from GitHub) |

The [import from beste.schule](docs/BESTE-SCHULE.md) of the school server needs
`beste.schule` (HTTPS) on the school server, and only while the admin imports.
Its OAuth client id (public client with PKCE, not a secret) is `BESTE_SCHULE_CLIENT_ID`
in `config/school.env`; left empty, the admin enters the school's own client id in the app.

With [caches](#caches) in the school, the devices that
use one reach these sources through it, and only the cache devices need the hosts; a
device without a cache (or whose caches do not answer) needs them itself.

*Install over the network* also sets the clock by NTP (UDP port 123,
`2.fedora.pool.ntp.org`); without it the firmware's clock is used.

The installer checks these hosts before it erases the disk, with one plain HTTPS
request per host (all at once, at most a few seconds): *Install over the network*
always, *Install from this stick* only if a cable is plugged in and the network comes
up (it never waits for a network). Each host's result is in the installer's log
(`goldfish-install.log`): reachable, certificate rejected, not found (DNS), no
connection, or another HTTP status (for example a block page). If the registry
cannot be reached, a network installation stops and erases nothing:

    Keine Verbindung zu ghcr.io/wi-wissen/goldfish-os.
    Die Quelle ghcr.io des Systems (Installation und Updates) ist nicht erreichbar: das
    Zertifikat von ghcr.io wurde abgelehnt (vermutlich prüft ein Webfilter die
    verschlüsselten Verbindungen). Der Webfilter der Schule muss ghcr.io,
    pkg-containers.githubusercontent.com durchlassen.
    Es wurde nichts gelöscht.

If an app source cannot be reached, the installer warns, waits 15 seconds (or a key)
and installs; the apps follow as soon as the device reaches their source:

    Warnung: Nicht alle Quellen der Apps sind erreichbar.
      Die Quelle dl.flatpark.org ist nicht erreichbar: das Zertifikat von
      dl.flatpark.org wurde abgelehnt (vermutlich prüft ein Webfilter die
      verschlüsselten Verbindungen). Betroffene Apps: Marmota Office, Concat. Der Webfilter der
      Schule muss dl.flatpark.org, github.com, release-assets.githubusercontent.com
      durchlassen.

All reachable is one line ("Internetquellen der Apps: alle 4 Adressen erreichbar.").
An installed device runs the same check when an app cannot be installed; the
result is in the notice, in *Device Info* and in `journalctl -u goldfish-apps`.

## Tested and not tested

Tested, in virtual machines only (QEMU with UEFI firmware, in GitHub Actions): every
image is installed and checked by the VM test (reset at boot, accounts and polkit,
updates and their catch-up, *Check for updates now*, apps, desktop, Firefox,
Marmota Office, the boot menu password, a failed reset); every stick release builds both
sticks and tests an unattended installation from the full stick, an installation over
the network with the stick pulled after the questions, the refusal of a forced
installation from the network stick, the refusal of configuration files that cannot
be used (broken JSON, named with file and line), and a web filter that answers for a host with its own certificate (a blocked
registry stops a network installation before anything is erased; a blocked app source
is a warning during the installation from the stick, and on the installed system its
notice and *Device Info* name the source). The VM test logs in as `admin` over SSH; the admin login on the desktop has not
been tested. The VM test also updates a device of v1.0-rc6 to the image under test
(the one-time conversion of its settings), sets up printers of `rooms.json` against
two IPP Everywhere test printers (`ippeveprinter`) and changes the apps with
`apps.json`.

Not tested yet, on real computers (the checks before version 1.0):

- writing the sticks on Windows with Rufus and balenaEtcher;
- the `GOLDFISH` drive appearing on Windows after writing, and editing the
  configuration files there;
- printers of `rooms.json` on real printers, and the search for printers on the school
  server with them;
- an installation over real Wi-Fi;
- Secure Boot on real firmware;
- installing to an eMMC disk;
- the laptop lid on the charger and on battery;
- with *Restart for a new day* on: a laptop that slept over night: nothing of the old session is seen when it wakes up,
  also with a second screen, and it restarts; after a short sleep the work is there again;
- a film or a lesson on the projector past midnight is not cut off;
- printers and projectors (HDMI, Network Displays);
- opening the boot menu on real firmware.

# Technical reference

## Image

```
ghcr.io/wi-wissen/goldfish-os:latest      (the same image as :stable)
ghcr.io/wi-wissen/goldfish-os:stable
ghcr.io/wi-wissen/goldfish-os:testing
ghcr.io/wi-wissen/goldfish-os:<version>
ghcr.io/wi-wissen/goldfish-os:build-<version>
```

Every push to `main` and every manual run of the workflow
[`build-image`](.github/workflows/build-image.yml) on `main` builds a new image. So does a
weekly run in the night to Sunday, which brings the security updates of Fedora and of the
school server's containers to the channel *Test*; *Stabil* never moves by itself. Pushes
that only change the website (`site/`), the documentation (`docs/`), this README, the
VM test or the installer stick do not create a new image version. A manual run on another branch builds
the image and runs the full VM test on it, but publishes nothing (the image goes to the
tests as an artifact that is deleted after a day). An image version has the form
`YYYY.MM.DD.N` (UTC date, `N` counts the builds of that day).

An image gets its version tag and becomes `:testing` only after it passed the VM test:

1. The image is built and pushed as `:build-<version>`.
2. The VM test ([`test-vm`](.github/workflows/test-vm.yml)) installs that build in a
   virtual machine and checks it.
3. If the test passed, the image is signed, and the same digest gets the tags `:<version>`
   and `:testing` (job *Sign and release as testing*).

If the test fails, the build keeps only `:build-<version>`, and `:testing` stays on the
previous version. So a version tag always names a tested image. Builds from before
20 December 2026 got their version tag before the test; the version list of *Device
setup* leaves them out, because it offers a version only if `:build-<version>` exists
too. Nothing is pushed or
released if `main` has received a change to the image in the meantime (that commit gets
its own build), or if an old run is started again. Commits that build no image (the
`paths-ignore` list of the workflow: website, documentation, README, VM test, installer
stick) do not
stop the release; [`.github/main-unchanged.sh`](.github/main-unchanged.sh) decides this
and reads that list from the workflow file.

### Signature

[`.github/sign-image.sh`](.github/sign-image.sh) signs the digest of a tested image with
the project's key and then asks for it the way a device does. The signature lies next to
the image in the registry (tag `sha256-<digest>.sig`), belongs to the digest and therefore
holds for every tag, and also comes through the caches of a school. The public keys are in
`config/signing/`: `main.pub` for the key in use and `spare.pub` for the one kept offline.
The build puts them into `/usr/share/goldfish/signing/`.

The devices accept the image only with a signature by one of these keys, from the registry
and from a cache alike (`/usr/share/containers/policy.json`, written by
[`build/image-signing.py`](build/image-signing.py)). They take the containers of the school
server, which are pinned by digest, as they are and refuse images of any other registry; to
use one on a device, for example with `podman`, copy the file to
`/etc/containers/policy.json` and add its registry there. A device that refuses an update keeps
its version, and Device Info says so. The installer checks the signature before it erases
the disk. A version from before the signature can be used only if it is signed afterwards.

To ask whether an image has a valid signature, without downloading it:

```
.github/sign-image.sh --verify ghcr.io/wi-wissen/goldfish-os:testing
```

### Update channels

Each device follows one channel:

| Channel | Device setup | Tag | Gets | Default on devices installed from |
| --- | --- | --- | --- | --- |
| `testing` | *Test* | `:testing` | every version that passed the VM test, automatically, at least once a week | the stick of a pre-release: tag with `-alpha`, `-beta` or `-rc`, for example `v3.1-beta1` |
| `stable` | *Stabil* | `:latest` | a version the maintainer released as stable, by hand, after trying it on real hardware | the stick of a stable release: tag without suffix, for example `v3.1` |
| a version, for example `2026.12.20.1` | *Feste Version* | `:<version>` | nothing new: it stays on that version | |

The version number does not say the channel: the same version is first on *Test* and
later, unchanged, on *Stabil*. Only a stable release moves `:stable` and `:latest`: the
workflow [`build-stick`](.github/workflows/build-stick.yml), started by hand with the
release tag and the tested version (Device Info shows it), gives exactly that image, by
its digest, both tags ([`.github/promote-image.sh`](.github/promote-image.sh)); nothing is
rebuilt.

Where the channel is set:

- **Without a school server:** `updates` in [device.json](#devicejson) (default: the
  channel of the stick the device was installed from), or *Device setup* → *Gerät* → *Updates*: *Kanal* (*Stabil*, *Test*,
  *Feste Version*) and, for a fixed version, *Version*, which lists the 20 newest tested
  versions of the registry (version tags with a `:build-<version>` beside them).
- **With a school server:** only on the server, in *Device setup* → *Server* →
  *Updates*: one channel for the school, and *Räume mit anderem Kanal* for rooms that
  follow another one (the room is the first part of the device name). A paired device
  gets the channel of its room in the answer to its report, before each update check,
  and *Device setup* shows it read-only; the server's app *Schulserver* shows each
  device's channel on its page *Geräte*.

`goldfish-update` follows the channel's tag: when the tag changes, with `bootc switch`
(also to an older version, for example from *Test* back to *Stabil*), otherwise with
`bootc upgrade`, which on a version tag finds nothing new. While the channel stays the same,
it refuses an image with an older version than the device has had from it, so neither the
registry nor a cache can take a device back unnoticed; moving a tag back to an older version
therefore reaches only devices that have not had the newer one. The admin can always choose
an older version: *Device setup* says that it lacks the security updates since then, and
Device Info warns once the running version is more than 60 days old. A cache serves every channel
its devices follow: zot asks the registry for the tag at each request and keeps a tag
that devices pulled in the last 30 days.

The version, the build date and the Git commit are recorded

- in `/usr/lib/os-release` as `IMAGE_VERSION`, `GOLDFISH_VERSION`,
  `GOLDFISH_BUILD_DATE` and `GOLDFISH_GIT_COMMIT`, and
- in the image labels `org.opencontainers.image.version`, `.created` and `.revision`.

## The day of the session

`guest` is reset at every boot and when it signs out. Whoever just walks away does
neither. With `"daily_restart": "on"`
a device that goes on with a session of an earlier day therefore restarts. The school sets it
in [desktop.json](#desktopjson), which the school server hands out (*Device setup*, page
*Server*, *Geräte für einen neuen Tag neu starten*); a device can have its own value in
[device.json](#devicejson) (page *Gerät*). It is off by default: a device may be left on over
night on purpose, to finish some work. The school server itself follows only its own value.
Devices with a system that does not know the setting yet refuse the server's `desktop.json`
until they have updated. `goldfish-day` looks every five minutes and after waking up;
`/usr/libexec/goldfish/goldfish-day --show`, as root, says what it knows and would do.

- **Which day.** The day of the last start, counted back from now by the time really
  passed (`CLOCK_BOOTTIME`, which goes on during sleep). A clock that is set right while
  the device runs therefore changes nothing. As long as the network has not confirmed the
  clock since the start, 12 hours must really have passed as well.
- **Who is there.** Nobody, after 30 minutes without a key or the pointer. A program that
  keeps the screen on (a film, a presentation) or wants no restart (Files while it copies)
  holds it back until four hours without input. A closed lid counts at once, unless
  another screen is connected. The restarts are spread over the first 30 minutes after
  midnight.
- **Never** while an update, the installation of the apps or the first set-up runs, or
  while somebody else than `guest` is signed in, and not on a device that nobody has used
  since its start.
- **After a night asleep** the cover, a plain surface without a text, drawn before the device sleeps, stays until the
  restart; on the same day it goes at once. If the service or the extension fails, the
  session is shown: an error must not cost anybody's work of today.

## Forgotten files

What somebody saved only in the shared account is gone after signing out. With
`"keep_files": {"keep": "on"}` the device keeps it for a while. It is off by default. The
school sets it in [desktop.json](#desktopjson) (*Device setup* of the school server, page
*Server*, *Dateien nach dem Abmelden aufheben*), a device can have its own setting in
[device.json](#devicejson) (page *Gerät*). It applies from the next session on, and the note
in *Downloads* says so.

- **What.** The files in *Downloads* and other visible files in the home folder, also after
  a restart or a power cut without a sign-out. Not the browser's data, hidden files and
  folders, links, and the note itself.
- **Where.** `/var/lib/goldfish/kept-files/`, one folder per session, named after its begin
  and end: `2026-12-30 10.42 bis 11.25`. They are other people's files, so only the
  main password opens them: in the account `admin` click *Aufgehobene Dateien* in the
  sidebar of *Dateien* and copy the file to your own folder or a stick. `guest` is a shared
  account, so look for the device and the time, not for a name.
- **Limits.** A session with more than `session_mb` megabytes (500) is not kept at all;
  only the files that would be kept count. After `days` (14) the files are deleted. All
  sessions together use at most `disk_percent` (10) percent of the disk, the oldest goes
  first; when the disk is almost full, too.
- **Switched off** again, nothing new is kept, and what is there goes after its time.
- The disk is not encrypted: whoever takes it out can read these files.

`goldfish-home-cleanup` does this in the background after every reset and once a day.
- **Teacher PCs** follow the same rules: they use the same account.

The VM test (`.github/test-vm/day-test.sh`) sleeps for real (S3) and passes midnight. It
has no lid and no second screen, and does not wake up from the lighter sleep `s2idle` that
many laptops use; these are on the test plan, "At school".

## The login screen

- **At the start** the shared account `guest` logs in automatically. Per device,
  *Device setup* (page *Device*, *At the start*: *Gast automatisch anmelden* or
  *Anmeldebildschirm zeigen*) or `"login": "screen"` in [device.json](#devicejson)
  shows the login screen instead; the setting takes effect at the next start
  (`goldfish-apply-setup` writes `AutomaticLoginEnable` into GDM's runtime
  configuration `/run/gdm/custom.conf` at every boot, before the login screen starts;
  the image's `/etc/gdm/custom.conf` is not changed).
- **After logging out** the login screen lists the shared account (*Gast*, or the name
  `account_name` in `desktop.json` gives it), *Admin* and any
  further accounts. A click on the shared account signs in without a password, into a new
  home folder. Until that is ready the login screen refuses the shared account and says
  why (`pam_nologin` with the file `/run/goldfish/guest-locked`, `build/login-lock.sh`).
  *Switch user* is switched off for `guest`: the way to another account is signing out.
- **Power button.** The login screen shows a round power button at the bottom right,
  directly left of GNOME's accessibility button, as on Windows. A click opens a small
  menu upwards with *Ausschalten* and *Neu starten* (the extension
  `goldfish-greeter-power@wi-wissen.github.io`, which runs only on the login screen;
  labels from GNOME's translations). Both act at once, without a countdown. The power
  entry in the top bar's system menu stays, because GNOME offers no public way to
  hide it. The power key of the computer powers off on the login screen
  (`power-button-action='interactive'` in `config/dconf/gdm.d/`, which only the login
  screen reads; in the accounts it keeps GNOME's default, suspend). The power key's
  behaviour is not tested automatically: in a virtual machine GNOME always powers off.
- **Further local accounts** are possible, for example for a teacher who wants to keep
  files on one device. Log in as `admin`, open *Settings → System → Users*, unlock
  with the main password and choose *Add User…*: a standard account (not
  *Administrator*) with its own password. It appears on the login screen and asks for
  its password. Such an account keeps its files like `admin`, has GNOME's lock screen
  and none of the restrictions or resets of `guest`. At every start the reset of
  `guest` also empties the entries of other users in `/var/tmp`; the reset after a
  sign-out leaves them alone. Remove an account
  again in the same place.
- **How `guest` signs in without a password:** Fedora's PAM stack of the login screen
  (`/usr/lib/pam.d/gdm-password`) begins with `pam_selinux_permit`, which lets the users
  listed in `/etc/security/sepermit.conf` in without a password while SELinux is
  enforcing (otherwise it refuses them). Only the login screen uses it: `su`, `sudo`,
  the text console and SSH check the password field of `guest`, which is `*` (no
  password matches; not `!*`, which AccountsService reports as locked, so that the login
  screen would leave the account out), and sshd denies `guest` in any case
  (`sshd_config.d/60-goldfish.conf`; sshd is off on Goldfish OS, and so are the SSH sockets
  systemd would make by itself).

## How a device works

| What | Where |
| --- | --- |
| Shared account `guest`: logs in automatically (or by a click on the login screen, see [The login screen](#the-login-screen)), no password, no sudo | `system/usr/lib/sysusers.d/goldfish.conf`, `system/etc/gdm/custom.conf`, `/etc/security/sepermit.conf` (`build/30-system.sh`) |
| Its home is new at every boot, before `systemd-logind` and the login screen start, and after every sign-out, without a restart. It is an overlay (OverlayFS): below lies the template (`/etc/skel` and `config/home-template/`), prepared in `/var/lib/goldfish/home/` once per system update; what a session writes goes into a layer of its own, which the reset renames away and deletes in the background, so the change takes a fraction of a second. After a sign-out logind and systemd end all programs of `guest` first (5 seconds to end by themselves, then they are killed). Files of `guest` elsewhere, entries in `/var/tmp` of any user other than root and admin, the network connections `guest` made for itself (Wi-Fi networks and hotspots it joined; connections of root and admin stay), paired Bluetooth devices and the Bluetooth adapter's settings (name, visibility), colour profile assignments, crash dumps and print jobs still waiting in the queue are removed too; the power mode (tuned-ppd's files in `/etc/tuned`) is set back to the image's; radios switched off come back on (NetworkManager's state file is removed, and `systemd-rfkill` is masked, so no saved radio switch is restored) | `goldfish-reset-home`: `goldfish-reset-home.service` at boot, `goldfish-guest-session.service` after a sign-out (required by `user-runtime-dir@1000.service`), `logind.conf.d/50-goldfish-guest.conf`, `goldfish-home-cleanup.service` |
| No session of an earlier day, if `daily_restart` is on: restart after midnight or after waking up, the cover while the device sleeps ([The day of the session](#the-day-of-the-session)) | `goldfish-day` (`goldfish-day.timer`, `goldfish-day-sleep.service`), rules in `/usr/lib/goldfish/goldfish_day.py`, GNOME Shell extension `goldfish-day@wi-wissen.github.io` |
| Only *Downloads* among the standard folders of `guest`: Pictures and Videos point to *Downloads*, Documents, Music, Desktop, Templates, Public and Projects to the home itself in `~/.config/user-dirs.dirs` (xdg-user-dirs' way of switching a folder off; `xdg-user-dirs-update` at login keeps them and creates no folder), and Files' bookmarks (`~/.config/gtk-3.0/bookmarks`) list only *Downloads*. *Downloads* holds a note that sorts before ordinary file names (`0 BITTE LESEN.txt`; Files sorts a leading `_` as if it were not there and digits before letters; a name that starts with punctuation and a digit, such as `(1) Bild.png`, still comes before it, so no name is first in every case), in the system language: the folder is emptied at every sign-out and restart, keep work on the network drive (*Meine Dateien*, only if the device has `netdrives.json`) or a USB stick or cloud. Written for every new home, so a deleted note comes back. GNOME's screenshots go to `~/Downloads/Bildschirmfotos` and screen recordings to `~/Downloads/Bildschirmaufzeichnungen`: GNOME Shell always adds this subfolder to the Pictures and Videos folder, there is no setting for it; created at the first screenshot or recording, the subfolder is listed above the note, because Files shows folders first. Side effects: LibreOffice offers the home folder to save in, Firefox keeps saving downloads in *Downloads*. The home folder is labelled *Lokaler Ordner* (English *Local folder*) instead of *Persönlicher Ordner* (*Home*) in Files, its path bar and the file dialogs, so that it is not mistaken for a network drive: gettext's own fallback, with `LANGUAGE=de@goldfish:de_DE` for the session of `guest`; the catalogs of the variant `de@goldfish` hold only this label (domains `nautilus`, which also draws the file dialog of the desktop portal, `gtk40`, `gtk30`), every other message comes from the German catalogs. `admin` is unchanged | `goldfish-home-folders` (called by `goldfish-reset-home`), texts in `config/downloads-note/<language>/` (`name`, `with-netdrives.txt`, `without-netdrives.txt`; English for a language without texts); the label: `build/home-label/<language>.po` (compiled by `build/40-language.sh` for each language of `LANGUAGES` that has one), `/etc/profile.d/goldfish-home-label.sh` (read by gnome-session's login shell, passed on to the session's services) |
| If the reset or the first-boot setup fails, the login screen does not start: `guest` is never logged in into an old home. The text console shows a message in English and German, and `admin` can log in there. If the reset after a sign-out fails, only `guest` is locked, until the next start | `gdm.service.d/goldfish.conf`, `goldfish-boot-failure@.service` |
| What `guest` may not do (install system software, firmware, lingering services, system network settings, firewall changes, system-wide colour profiles, setting a password or changing accounts in *Settings → Users*); Device setup only with a password | `system/usr/share/polkit-1/rules.d/10-goldfish.rules`, `09-goldfish-device-setup.rules` |
| Account of `guest` restored at every boot and after every sign-out: a password set some other way is removed again (`*`: no password matches; not `!*`, which would hide the account on the login screen), extra groups are removed, home directory and shell are reset; SSH is not enabled | `goldfish-reset-home` |
| Which password opens what ([Admin tasks](#admin-tasks)): one account for each polkit action, the root helpers' own checks, the PAM service `passwd` closed to `admin`; checked by `.github/test-vm/rights-test.sh` in a container of the image | `10-goldfish.rules`, `goldfish-apply-lessons`, `goldfish-server-lessons`, `/usr/lib/goldfish/goldfish_passwords.py`, `build/30-system.sh` |
| The school key on a device: encrypted with the admin password by `ssh-keygen`, opened in Klassenraum, the host certificate; checked by `.github/test-vm/test-school-key.py`, `rights-test.sh` and `classroom/tests/` | `/usr/lib/goldfish/goldfish_school_key.py`, `goldfish-askpass`, `classroom/goldfish-classroom-unlock` |
| Accounts `admin` (no root rights) and `root` (its password), device name, Wi-Fi, Firefox bookmarks, wallpaper, pointer speeds, desktop layout, app list, printers, network drives: the [configuration package](#the-configuration-package), stored without passwords in `/etc/goldfish/config/` | `goldfish-apply-setup`, run once at the first boot with the installer's package, by the admin tool *Device setup* (also its page *USB stick*), and at every boot (`goldfish-device-config.service`: Firefox policy, pointer speeds, the one-time conversion of version 1 settings) |
| Boot menu password: editing a boot menu entry or opening the GRUB command line asks for the user name `root` and the main password; starting an entry (also the previous version) needs no password. At the boot menu the keyboard always has the US layout: on a German keyboard y and z are swapped and most symbols are on other keys. If the password cannot be written, the first boot still goes on with a warning in the journal | `goldfish-apply-setup` writes `/boot/grub2/user.cfg` whenever the main password is set |
| Updates: two to five minutes after boot the device checks whether a newer image exists (`bootc upgrade --check`, a few kilobytes, no download). The download: two minutes after boot and every `UPDATE_INTERVAL`, each time after a random delay of up to `UPDATE_RANDOM_DELAY` (default 30min, drawn anew each time), `bootc upgrade` stages a newer image; it becomes active at the next restart, the device never restarts because of it. The delay keeps many devices on one internet line (a classroom switched on in the same minute) from downloading at the same moment. Catch-up for devices that are on only briefly: the check after boot counts, in `update-state.json` (`pending_boots`, once per boot), the boots on which it found an update that was not downloaded; from the third such boot it starts the download right away instead of after the random delay. A staged update sets the count back to 0 | `goldfish-update-check.timer`, `goldfish-update.timer`, `goldfish-update.service`, `build/update-timers.sh`; admin tool *Update now* |
| Device name, running version, last update check, waiting update (or a found update still to be downloaded); the button *Check for updates now* (also a menu action) runs the image update and the app update at once, in both accounts without a password, and shows the result. The button connects to the socket `/run/goldfish/check-now.sock`; for each connection systemd starts `goldfish-check-now@.service` as root, which answers only root, `guest` and `admin` (peer credentials of the connection), starts both update services and writes the result back. No polkit rule is involved: with a polkit rule that allowed starting a unit, the caller would also choose the job mode, which polkit does not see (`--job-mode=replace-irreversibly` would block every restart while the check runs). The service cannot be started with `systemctl` (`RefuseManualStart`). A press while a check runs waits for that check; within five minutes after the end of the last check (counted on the clock since boot, which a changed wall clock does not move) nothing is started again and the window says when the next check is possible, so repeated presses cause no further downloads | *Device Info* (`goldfish-device-info`, also `--text`, `--json` and `--check-updates [--text]`), `goldfish-check-now.socket`, `goldfish-check-now@.service`, `goldfish-check-now` |
| Taskbar (Dash to Panel, Fedora RPM; app icons 32 px with a small dot when running and a rounded highlight when focused; the windows of an app share one icon, with window previews on hover) and start menu on the Super key and on the start button, which shows GNOME's symbol for all apps (ArcMenu, pinned release from extensions.gnome.org); the session starts on the desktop, never in GNOME's overview (ArcMenu's `hide-overview-on-startup`, which since GNOME 50 misses when the extensions are enabled after the startup completes, so Goldfish's own extension `goldfish-desktop-start` closes the overview once per login in that case); window buttons, theme; no suspend on mains power, also not with the lid closed (`config/lid-switch.conf`, a logind drop-in: `HandleLidSwitchExternalPower=ignore`; on battery a closed lid suspends; maintainer's instruction of 13 Dec); restart, power off and log out act at once, without GNOME's 60-second countdown dialog (`logout-prompt=false`; an app that delays the end of the session, for example for an unsaved document, still brings up the dialog), and Ctrl+Alt+Del does nothing instead of logging out (maintainer's instruction of 15 Dec); defaults for every account in `config/dconf/local.d/`. No lock screen and the locked settings only for `guest` (`config/dconf/guest.d/`, selected by `/run/dconf/user/1000`, which the account cannot override); `admin` keeps GNOME's lock screen | `build/50-desktop.sh`, `config/dconf/`, `goldfish-reset-home`, `system/usr/share/gnome-shell/extensions/goldfish-desktop-start@wi-wissen.github.io/` |
| Two desktop layouts for `guest`, chosen per device with `layout` in `desktop.json` (default `taskbar`) or on the page *Desktop* of Device setup (*Anordnung*), from the next start: **Taskbar** (*Taskleiste*: Dash to Panel and ArcMenu as above, window buttons on the right) and **Dock** (GNOME's top bar; Dash to Dock, Fedora RPM, always visible at the bottom and centred, with a static blur of the wallpaper behind it and behind the top bar (Blur my Shell, Fedora RPM; the top bar turns black when a window touches it, nothing else is blurred), with the taskbar's pinned apps, a dot under running apps, the button for all apps at the left end, the trash and mounted removable drives at the right end after the separator; window buttons on the left; natural scrolling for mouse and touchpad). No hot corner in either, and one fixed workspace (no virtual desktops; `guest` cannot add one). Several monitors: the taskbar on every monitor with start button and clock, each showing all apps (as Windows 11 by default); one dock on the primary monitor, GNOME's top bar there only (as GNOME). In both: Alt+Tab goes through the windows with a preview of each, Super+Tab through the apps; Tiling Assistant (Ubuntu's maintained extension, Fedora RPM; windows snap to halves and quarters; the popup that offers a second window only in the taskbar) and GNOME Sushi (space bar in Files shows a preview). The layouts are `config/dconf/layouts/taskbar` and `dock` (the keys that differ; the build appends the extensions of the optional parts, My files and the classroom management, to both); `goldfish-apply-setup --boot` writes the device's into the dconf database `goldfish-layout`, which `guest`'s profile reads after the locking database `guest`. A person with a personal drive can choose their own in *Darstellung* (*Anordnung*), kept in `.goldfish.json`: it is switched in the running session into the database `goldfish-account` (in two steps, the old layout's extensions off, then the new one's on, under a still picture of the screen that fades out; `goldfish-desktop-start`), and the device's layout returns at the sign-out. `admin` always has the taskbar | `build/88-layouts.sh`, `config/dconf/layouts/`, `goldfish-apply-setup`, `system/usr/lib/goldfish/goldfish_appearance.py` |
| Wallpaper: `WALLPAPER` from `school.env`, or the device's own `/etc/goldfish/config/wallpaper.jpg`, the picture `desktop.json` names (a JPEG or PNG of at most 20 MB; *Device setup* can switch back to the default), or a picture of the selection that `desktop.json` `appearance.wallpaper` names. *Device setup* also sets the pointer speeds of `desktop.json` with two sliders, marked at the image's default | `goldfish-wallpaper.service` (links `/run/goldfish/wallpaper.jpg`) |
| System language, further languages, keyboard (`KEYMAP=layout` or `layout-variant`, for example `ch-fr`), time zone from `school.env` | `build/40-language.sh`, `build/keyboard.sh` |
| Pointer speeds of the shared account: `TOUCHPAD_SPEED` and `MOUSE_SPEED` from `school.env` (-1.0 to 1.0, optional; empty keeps GNOME's default 0), written as dconf defaults of `guest` (not locked); the build fails on another value. `pointer` in a device's `desktop.json` overrides them (the dconf database `goldfish-device`, read before the image's, effective at the next login). Tap-to-click is on for all accounts (`config/dconf/local.d/`); natural scrolling and the other mouse and touchpad settings are GNOME's defaults, none is locked | `build/pointer-speed.sh` |
| Replacement fonts (Liberation, Carlito, Caladea, Intos for Aptos) | `build/60-fonts.sh`, `build/intos.sha256` |
| Printers found in the network (CUPS, Avahi, cups-browsed), optionally only from known addresses (`config/printer-discovery.conf`); CUPS keeps no history of finished jobs, and jobs still waiting are removed at boot. With a `rooms.json` only its printers for the device's room are set up (driverless IPP, `lpadmin -m everywhere`; the first is the default printer; the service retries an unreachable printer with growing pauses up to an hour) and, while the file lists printers or says `only_released_printers`, cups-browsed does not run and announcements of printers do not reach Avahi (flag file `/var/lib/goldfish/printer-discovery-off`) | `build/50-desktop.sh`; `goldfish-printers.service`, `goldfish-printer-filter.service`, `cups-browsed.service.d/50-goldfish.conf` |
| Firewall: own default zone `goldfish`, which lets in only mDNS, DHCPv6, LocalSend (53317) and Network Displays (Miracast 7236/tcp and 7250/tcp; for Chromecast the TCP ports 32768-60999 from private networks, because the stream is served on a random port). Remote desktop and file or media sharing are not installed; neither is Parental Controls (`malcontent-control`, "Kindersicherung") | `system/usr/lib/firewalld/zones/`, `build/30-system.sh`, `build/20-remove-packages.sh` |
| Goldfish logo in Settings -> About and on the boot screen; Fedora's logos are replaced by `generic-logos` | `build/80-branding.sh` |
| Apps: installed system-wide from `config/flatpaks.list` (changed or replaced by a device's `apps.json`) at the first boot, after the network is up, with a progress notification; offline or interrupted, the service tries again after one minute, then with growing pauses up to one hour; apps removed from the list are uninstalled first, so an app that cannot be installed does not hold that up (apps installed by hand stay); if apps are missing, the users get one notice per day at most, which names each source that cannot be reached (checked against `required-hosts.json`, see [School web filter](#school-web-filter)), the reason and the affected apps, and each app that failed for another reason (*Device Info* shows the same); daily `flatpak update` in the background, after a random delay of up to `APPS_UPDATE_RANDOM_DELAY` (default 30min; a run missed while the device was off follows after the next boot, also delayed; the first installation is not delayed; catch-up: from the third boot on which the last completed app update is more than a day old, counted in `apps-state.json`, the boot run starts the update right away); Flathub without filter, Flatpak languages from `LANGUAGES`, overrides from `config/flatpak-overrides/` | `goldfish-apps.service`, `goldfish-apps-update.timer`, `goldfish-apps`; the build checks every entry at its source (`build/70-apps.sh`); a `.flatpakref` entry is installed from its copy in `config/flatpakrefs/`, and the build fails if the copy differs from the file at the URL |
| Default apps for PDFs, pictures, videos, office files | `config/mimeapps.list` (installed as `/etc/xdg/mimeapps.list`) |
| Firefox: uBlock Origin, Unhook, QR Beam and I still don't care about cookies force-installed (the buttons of uBlock Origin, Unhook and the cookie extension in the toolbar; QR Beam's button is in the address bar of web pages; the cookie extension answers cookie banners, because every site would ask again after cookies are deleted on close, and its button switches it off for a site it breaks; maintainer's instruction of 13 Dec). Extension updates: uBlock Origin and Unhook are installed from addons.mozilla.org's `latest` address and update themselves, because both are in Mozilla's Recommended Extensions programme (each version is reviewed by Mozilla before it is published), and uBlock Origin's filter lists update independently of the extension; I still don't care about cookies is not in that programme, so it is pinned to one version (`install_url` of that file, `updates_disabled`), and a new version is taken by changing the URL in `config/firefox/policies.json`; QR Beam comes from this project, and so does the web filter of the classroom management (Classroom Web Filter, installed the same way and also in private windows; it filters only while *Webfilter* is on in *Klassenraum*). uBlock filter lists, start page, no password saving, no autofill of payment cards and addresses, no primary password, no Firefox Relay or password generator; when Firefox is closed it deletes cookies and site data, active logins, history (with downloads), form data and cache (site permissions are kept: they are the same for every user of the account and gone at the next boot anyway; bookmarks, start page and the extensions' own data are not affected); no automatic translation offer for English pages (other languages are still offered; the translate button in the address bar stays, see Known limits); no extensions besides those of the policy (`ExtensionSettings` `"*"` blocked, Firefox's built-in new tab page allowed by name) and no `about:config`; after a crash or a killed Firefox the tabs do not come back, and closing the last window quits without asking; no account (sign-in/sync) button in the toolbar (`DisableAccounts`); the device's bookmarks in the bookmarks toolbar, shown only on the start and new tab page (`DisplayBookmarksToolbar` `newtab`; without bookmarks the toolbar stays hidden, `never`) (maintainer's instruction of 13 Dec); new tab page with the search box only (no shortcuts, highlights, stories or sponsored entries, locked; no sponsored suggestions in the address bar); default search engine "DuckDuckGo Schule" from the `SearchEngines` policy, sending DuckDuckGo's settings as POST data with every search (`km=m` centred, `k1=-1` no ads, `kax kak kaq kao kap kau kpsb=-1` no reminders, `kg=p` POST, so the search term is not in the address or the history), Firefox's own DuckDuckGo entry hidden; no telemetry; Firefox comes from Flathub (`org.mozilla.firefox`, installed with the other apps at the first boot); the language packs of `LANGUAGES` come with it (`org.mozilla.firefox.Locale`) and are allowed by name in the policy during the build | `config/firefox/policies.json`, on the device in the Flatpak's extension point `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json` (root only; Firefox reads it as `/app/etc/firefox/policies/policies.json`); the device's bookmarks are merged in by `goldfish-apply-setup` |
| Firefox profile of `guest` with the extensions already installed and the Unhook switches set: generated during the build by starting Flathub's Firefox build once (in a build stage, at `~/.var/app/org.mozilla.firefox/config/mozilla/firefox`, the place the Flatpak uses), then part of the home template. Deviation from the specification, which puts the Unhook switches into the profile in `home-template`: the profile is not in the repository; the switches are kept in `extension-settings.json` and written into the generated profile, and the build fails if Unhook has no setting of that name | `build/firefox-profile.sh` (build stage) and `build/75-firefox.sh`, switches in `config/firefox/extension-settings.json`; the build log lists the versions of Firefox and of the extensions in the template |
| Login keyring of `guest` without a password (plain format), so that apps storing a secret do not ask for a keyring password; its content is gone with the home | `config/home-template/.local/share/keyrings/login.keyring` |
| Concat starts in German: its language does not follow the system language (`LANG`), so the home template sets `"locale": "de"` in its settings file (the file Concat 0.2.14 writes, with all other values at their defaults; Concat keeps the value when it rewrites the file) | `config/home-template/.var/app/app.concat.editor/config/app.concat.editor/settings.json` |
| Connections (RDP/VNC client) starts without its welcome assistant (GSettings key `first-run` of `org.gnome.Connections`, in the keyfile the Flatpak uses without dconf access) and may take the keyboard shortcuts during a connection without asking (permission store table `gnome`, id `shortcuts-inhibitor`, set at every login, as for Klassenraum's "Steuern") | `config/home-template/.var/app/org.gnome.Connections/config/glib-2.0/settings/keyfile`, `system/etc/xdg/autostart/io.github.wi_wissen.GoldfishOS.KeyboardShortcuts.desktop`, `system/usr/libexec/goldfish/goldfish-allow-shortcuts` |
| Parabolic (Video Downloader) starts without its copyright notice: Parabolic imports this `config.json` into its own database at the first start and deletes it | `config/home-template/.var/app/org.nickvision.tubeconverter/config/Nickvision Parabolic/config.json` |
| LocalSend shows other devices the device name (for example `r310-01`) instead of a random alias: the reset writes the current host name into LocalSend's settings in `guest`'s home (`shared_preferences.json` in its Flatpak data directory, key `flutter.ls_alias`, plus the installed version as `flutter.ls_whats_new` so that no "What's new" page appears). A new name from *Device setup* applies from the next start on. `admin`'s LocalSend keeps its own alias | `goldfish-reset-home` (step 10) |
| Marmota Office (*Texte*, *Tabellen*, *Präsentationen*): replaces LibreOffice; language, replacement fonts for Aptos/Calibri/Cambria and the start without dialogs are the app's own defaults, new files are DOCX, XLSX and PPTX. Access to the home folder and to the network drives, where it writes its lock file beside an open document | `config/flatpak-overrides/net.wi7.MarmotaOffice`, `config/mimeapps.list` |

Units, scripts and tools are in `system/`, which mirrors the file system of the image
(`system/usr/bin/x` becomes `/usr/bin/x`). Device state lives in `/etc` and `/var` and
survives updates: `/etc/hostname`, the admin account, the NetworkManager connection
`goldfish-wifi` (with the Wi-Fi password, readable by root only; encrypted on a device
with a TPM 2.0, see [Secrets on the disk](#secrets-on-the-disk)),
`/etc/goldfish/config/` (the configuration package without `admin.json` and without
the Wi-Fi password), `/var/lib/goldfish/printers-state.json` (the printer queues it set up),
the Firefox policy in `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/`, `/var/lib/goldfish/update-state.json`, the
Flatpak apps in `/var/lib/flatpak` (with `/var/lib/goldfish/apps-state.json`) and the
boot menu password in `/boot/grub2/user.cfg`.

A device follows `IMAGE` from `config/school.env` with the tag of its update channel (see
[Update channels](#update-channels)). The optional file `/etc/goldfish/update-image`
replaces `IMAGE` on one device (a tag in it is ignored); the VM test uses it to point the
device to a local registry.

The installer leaves the configuration package for the first boot in
`/var/lib/goldfish/setup/` (the JSON files and the wallpaper `desktop.json` names). It
must create this directory with mode `0700`, owned by root, because `admin.json` and
`network.json` hold passwords; the first-boot setup
overwrites its files (`shred`) and deletes it after it has applied the settings. The
overwrite is best effort: on an SSD the old blocks may survive until the disk reuses them.

`school.env` is read as text, never run as shell code. Values with
spaces or ` #` belong in quotes; without quotes, ` #` starts a comment. The full rules
are in [`env-value`](system/usr/libexec/goldfish/env-value), the shell helper that the
build, the workflows and the device use; the Python tools follow the same rules.

The workflow [`test-vm`](.github/workflows/test-vm.yml) installs every pushed image in a
virtual machine and checks this behaviour; its screenshots are attached to the run. The
test of a single device runs in parts side by side (`.github/test-vm/run-part.sh`); a
failure ends only its part, and by hand the workflow also runs one part alone.
There are fast tests without an image build,
[`test-server`](.github/workflows/test-server.yml): the workflow lays the branch over the
published image in one derived layer and runs scripts of `.github/test-vm/`. A push to a
branch starts only the tests its files need (`.github/test-vm/which-tests.py`; a file no
rule knows starts all); by hand it runs one script (`server-test.sh` is the server test in
one piece) or all.

**Settings from the school server** (optional, [`server/`](server/)). With *Einstellungen
verteilen* switched on (*Device setup* → *Server* on the school server), the school
server hands every paired device its own `network.json` (with the password of its own
Wi-Fi connection), `apps.json`, `desktop.json` with the wallpaper, `rooms.json`,
`netdrives.json`, `classroom.json` and the two passwords, as an `admin.json` that holds
the hashes the server has itself (`password_hash`, admin's hash from `/etc/shadow`, and
`boot_hash`, the boot menu's PBKDF2 hash) and, beside the files, `root_hash`, the hash
of the main password; never a plain password.
Only over the pinned HTTPS connection, and only to devices with a token. A device fetches
them at every boot and update check (`goldfish-server-client report`) and applies a
changed file with `goldfish-apply-setup --package`, exactly as the page *USB stick*; the
answer carries an ETag, so an unchanged check transfers nothing. A topic the server has
no file for stays as it is. Never distributed: `device.json` (name, teacher PC, *Beim
Start*, roles), `server.json`, tokens, SSH host keys and the server's TLS key.
*Server wechseln* on the old server announces the new server's address and certificate
fingerprint with every answer to a report; a device switches only after it reached the
new server, found exactly that fingerprint and was accepted there with its token,
otherwise it stays with the old one. The new server learns the tokens from the backup:
*Sicherung erstellen* on the old server writes one archive (GNU tar, gzip:
`goldfish-backup.json` first, then `settings/` as they are handed out, `server/` with the
device list with the tokens' hashes, `accounts/` with the accounts and groups, their
password hashes and the audit log, and with *Mit Dateien* `goldfish/`, every folder of
`/var/srv/goldfish` with numeric owners and modes); *Aus Sicherung wiederherstellen* on
the new server unpacks and checks it in a hidden folder on the same file system, then
replaces settings, device list, accounts and, if the archive holds them, all files; the
new server keeps its own name, roles, certificate and `server.json`. **The archive holds
the Wi-Fi password, the passwords' hashes and, with files, every file of the
server: keep it like the stick.** A device that was off for the whole change is paired
again by hand.

## The configuration package

The settings of the devices installed from a stick are a package of JSON files on the
stick's `GOLDFISH` drive, one file per topic. **Every file is optional**: without a file
the default applies, or the feature is off. Only files at the top level of the drive
count (also when Windows saved them as `name.json.txt`; the letter case does not
matter); other files are ignored. The folder `examples` on every stick holds the files
below. The website explains each file for schools, one page per file in English and
German ([site/config/](site/config/index.html)), written by `build/site-docs.py` from
the example files; this section is the technical reference. `build/check-config-docs.py` (run by the stick workflow and before every site
deployment) checks that both document the same keys, carry exactly the example files of
`installer/stick/examples/`, and that every example passes the device's checks.

The guides of the school server on the website ([site/server/](site/server/index.html),
a step is a picture and one or two sentences) are written by the same script from one
file per page in [`build/site-guides/`](build/site-guides/README.md). Their pictures come
from the school server's VM tests, which save the screens with the image's wallpaper in
`artifacts/site-shots/` (`site_shot` in `.github/test-vm/server-site-shots.sh`);
`build/site-shots.py` cuts them and writes the WebP files in `site/img/server/`.

Each file's page on the website ends with its complete example and an editor for that
file: it opens the example, the default list or the school's own file (button or drag and
drop), checks it while typing and downloads it. The same editor for all files at once,
`installer/stick/config-editor.html`, is one self-contained page (plain JavaScript, no external
scripts, fonts or requests, enforced by its Content-Security-Policy) that fills in, opens
and checks these files in the browser and downloads them one by one or as a ZIP built in
the page. `build/site-docs.py` writes it from `build/config-editor.html.in` by inlining
the shared `site/assets/config-core.js`, `config-editor.js` and `config-editor.css`, which
the file pages load directly; `--check` fails when it is stale. It is not on the website; the
stick build copies it as `examples/config-editor.html`.
`build/check-site-editor.js` opens the pages for `apps.json`, `rooms.json` and
`netdrives.json` in Chromium, in both languages at 1280 and 390 pixels wide, and the
all-in-one editor offline, and checks layout, examples, downloads and messages. Its checks are a JavaScript
port of `goldfish_config.py`; `build/check-config-editor.py` (next to
`check-config-docs.py` in the same workflows) runs the page's script in Node on about a
hundred files and fails on any difference in the problems (file, line, English and
German text) or in the files the page writes, and when an example does not come back
unchanged.
`build/check-site-links.py` fails when a relative link, picture or anchor of a page in
`site/` points to a file or id that does not exist.

Rules for every file: UTF-8 with or without byte order mark (Notepad's default), or
UTF-16 with byte order mark (Notepad's "Unicode"; UTF-16 without byte order mark is
refused), CRLF or LF line ends, standard JSON (texts in
double quotes, `true`/`false` and numbers without quotes, no comma after the last entry,
no comments). Every file is an object with `"version": 1`.
Unknown keys are refused, so that a typing error does not go unnoticed. The installer
checks all files before it erases anything, the page *USB stick* the files switched on
before it changes anything, and both name each problem with file, line and reason, in the installer's
language. The checks are in
[`goldfish_config.py`](system/usr/lib/goldfish/goldfish_config.py), the same code on
the installer and on the device.

What happens to the files:

- **Installation**: the installer copies the package into memory and leaves it for the
  first boot in `/var/lib/goldfish/setup/` (mode 0700), with `device.json` from the
  kernel arguments, the file or the questions. The first boot applies it and deletes
  the directory (overwritten first). The non-secret files are kept in
  `/etc/goldfish/config/` in the same format (mode 0644; `netdrives.json` must be
  readable for the network drive tool in the users' sessions; `classroom.json` and
  `server.json` mode 0600, root only): `admin.json` is never
  stored, its passwords only set the accounts and the boot menu, and `network.json` is
  stored without `wifi.password`, which is only in NetworkManager's connection file
  (mode 0600, root), so that `guest` cannot read it. On a device with a TPM 2.0 the
  secrets are encrypted on the disk (see [Secrets on the disk](#secrets-on-the-disk)).
- **Later, on one device**: *Device setup* (admin) shows the applied package and changes
  name, Wi-Fi, passwords, bookmarks and wallpaper. Its page *USB stick* applies the
  files of an installer stick that are switched on there (all are, at first), but never
  the device name of `device.json` (a stick names one device); every topic switched off
  or not on the stick stays as it is (without `network.json`
  the device keeps its Wi-Fi, without `admin.json` its passwords; a `network.json`
  without `wifi.password` keeps the saved password). *Reset* (school key: *Remove*) on a page of
  *Device setup* removes `apps.json`, `desktop.json`, `rooms.json`, `netdrives.json` or
  `classroom.json` from the device. If the stick's `device.json` sets `role`,
  `login` or `updates`, the page *USB stick* applies them (the device still keeps its
  name); otherwise the device keeps the role, the start behaviour and the update channel
  set in *Device setup*.
- **An image that cannot read the stick's files yet** is refused by the installer
  before it erases anything. Every image carries the label
  `io.github.wi-wissen.goldfish-os.config-version` (read with `skopeo inspect` from the
  stick or the registry), the version of the file format it reads; the installer needs
  at least the version it writes. The number rises only with a breaking change of the
  file format, so an older stick keeps working with newer images, and a stick only has
  to be made anew after such a change. Images before version 2 have no label.

### device.json

For schools, explained step by step: [goldfish-os.de/config/device/](https://goldfish-os.de/config/device/)
([German](https://goldfish-os.de/de/config/device/)).

Room and number of **one** device; the device is named `<room>-<number>`. Without it
the installer asks (or takes the kernel arguments `goldfish.room=` and
`goldfish.number=`, which win over the file). Use it only on a stick for one device.

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `room` | text | letters a-z and digits (upper case is turned into lower case) | required |
| `number` | text | letters a-z and digits; room and number together at most 62 characters | required |
| `role` | text | `"teacher"` for the teacher PC of the room (the app *Klassenraum* without a password, see [classroom.json](#classroomjson)), or `"pupil"` | `"pupil"` |
| `server` | true/false | `true` makes the device the [school server](#serverjson), `false` keeps it from taking the role by the name in `server.json` (Device setup, page *Server*, switch *Schulserver*) | the name in `server.json` |
| `cache` | true/false | `true` gives the device the role cache (switch *Updates zwischenspeichern* in Device setup): it keeps the system image and the apps for the other devices (see [Caches](#caches)) | `false` |
| `login` | text | what the device shows at the start: `"automatic"` signs `guest` in automatically, `"screen"` shows the login screen (a click on the shared account signs in without a password; see [The login screen](#the-login-screen)) | `"automatic"` |
| `daily_restart` | text | whether the device restarts for a new day: `"on"`, `"off"`, or `"school"` for what [desktop.json](#desktopjson) says (*Für einen neuen Tag neu starten* in Device setup; see [The day of the session](#the-day-of-the-session)) | `"school"` |
| `keep_files` | object | the same as in [desktop.json](#desktopjson) for this device; `"keep": "school"` follows what desktop.json says (*Dateien nach dem Abmelden aufheben* in Device setup; see [Forgotten files](#forgotten-files)) | `{"keep": "school"}` |
| `updates` | text | the update channel: `"stable"`, `"testing"` or a fixed version such as `"2026.12.20.1"`; a device paired with a school server follows the server's channel instead (see [Update channels](#update-channels)) | `"stable"`; from the stick of a pre-release `"testing"` |

<!-- example: device.json -->
```json
{
  "version": 1,
  "room": "r204",
  "number": "07"
}
```

### network.json

For schools, explained step by step: [goldfish-os.de/config/network/](https://goldfish-os.de/config/network/)
([German](https://goldfish-os.de/de/config/network/)).

The Wi-Fi network the devices join (WPA2/WPA3 personal or open; enterprise Wi-Fi with
user names is not supported), with its password. Without the file, or without `wifi`:
network cable only. Without `wifi.password` the installer asks for it on every device.
**With the password the file holds a secret: keep the stick in a safe place.** The
device keeps the file without the password (see above).

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `wifi.ssid` | text | the network's name, at most 32 bytes | required in `wifi` |
| `wifi.password` | text | 8 to 63 characters, or `""` for an open network | asked |
| `wifi.hidden` | `true`/`false` | `true` if the network does not show its name | `false` |

<!-- example: network.json -->
```json
{
  "version": 1,
  "wifi": {
    "ssid": "School Wi-Fi",
    "password": "wifi-password",
    "hidden": false
  }
}
```

### admin.json

For schools, explained step by step: [goldfish-os.de/config/admin/](https://goldfish-os.de/config/admin/)
([German](https://goldfish-os.de/de/config/admin/)).

The main password and the admin password (which one opens what: [Admin tasks](#admin-tasks)).
The installer asks on every device for one that is missing here.
**Never stored on the device and never shown or logged; keep the stick in a safe
place.**

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `password` | text | the admin password (account `admin`), for teaching; at least 12 characters, not the example value `change-me` | the installer asks |
| `root_password` | text | the main password (user `root`, also of the boot menu), for everything; at least 12 characters, not `change-me` and not the same as `password` | the installer asks |

<!-- example: admin.json -->
```json
{
  "version": 1,
  "password": "change-me",
  "root_password": "change-me"
}
```

### apps.json

For schools, explained step by step: [goldfish-os.de/config/apps/](https://goldfish-os.de/config/apps/)
([German](https://goldfish-os.de/de/config/apps/)).

Changes the app list of the image (`config/flatpaks.list`) for the devices of this
stick. Without it: the image's list. Either `add` and `remove`, or `apps`, which
replaces the whole list. An entry is a Flatpak app ID from Flathub or the `https://`
address of a `.flatpakref` file, which the device downloads with certificate checks and
whose source it trusts. Apps no longer in the list are uninstalled at the next run of
`goldfish-apps`. The installer's host check also covers the sources of these apps.
The site page shows the default list with the apps' names and as a complete `apps.json`
with `apps`; both are generated from `config/flatpaks.list` by `build/site-docs.py`.

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `add` | list of texts | app IDs or `.flatpakref` addresses added to the image's list | none |
| `remove` | list of texts | entries removed from the image's list | none |
| `apps` | list of texts | the whole list, instead of the image's (not with `add`/`remove`) | the image's list |

<!-- example: apps.json -->
```json
{
  "version": 1,
  "add": ["org.gnome.Characters"],
  "remove": ["org.nickvision.tubeconverter"]
}
```

### desktop.json

For schools, explained step by step: [goldfish-os.de/config/desktop/](https://goldfish-os.de/config/desktop/)
([German](https://goldfish-os.de/de/config/desktop/)).

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `bookmarks` | list of `{"title", "url"}` | Firefox bookmarks in the bookmarks toolbar; `url` with `http://` or `https://` | no bookmarks, toolbar hidden |
| `wallpaper` | text | file name of a JPEG or PNG picture next to `desktop.json`, at most 20 MB | the image's wallpaper |
| `pointer.touchpad_speed` | number | -1.0 (slow) to 1.0 (fast) | `TOUCHPAD_SPEED` of `config/school.env` |
| `pointer.mouse_speed` | number | -1.0 to 1.0 | `MOUSE_SPEED` of `config/school.env` |
| `layout` | text | `"taskbar"` or `"dock"` | `"taskbar"` |
| `appearance.style` | text | `"light"` or `"dark"` | `"light"` |
| `appearance.accent` | text | `"blue"`, `"teal"`, `"green"`, `"yellow"`, `"orange"`, `"red"`, `"pink"`, `"purple"` or `"slate"` | `"blue"` |
| `appearance.wallpaper` | text | a picture of the selection in the image: its file name in `config/wallpapers/` without `.jpg` | the image's wallpaper |
| `daily_restart` | text | `"on"` or `"off"`: the devices restart for a new day; `daily_restart` of [device.json](#devicejson) wins (see [The day of the session](#the-day-of-the-session)) | `"off"` |
| `keep_files` | object | whether files saved only in the shared account are kept for a while: `keep` (`"on"` or `"off"`) and the limits `session_mb` (500), `days` (14) and `disk_percent` (10); `keep_files` of [device.json](#devicejson) wins (see [Forgotten files](#forgotten-files)) | `{"keep": "off"}` |
| `account_name` | text | the name of the shared account on the login screen, for example `"Schule"` or `"Bibliothek"`: 1 to 40 characters without `:`, `,` and `&`; the account itself is always `guest` | *Gast* on a German system, otherwise *Guest* |

The pointer speeds, style and accent colour apply to the shared account from its next login,
the layout from the next start. `appearance` is the device's default for the choices of
*Darstellung*: a person with a personal drive chooses their own there, and after
*Abmelden* the device's default applies again. A `wallpaper` of its own wins over
`appearance.wallpaper`.

<!-- example: desktop.json -->
```json
{
  "version": 1,
  "account_name": "School",
  "bookmarks": [
    { "title": "LernSax", "url": "https://www.lernsax.de" },
    { "title": "Timetable", "url": "https://example.org/plan" }
  ],
  "wallpaper": "wallpaper.jpg",
  "pointer": {
    "touchpad_speed": 0.3,
    "mouse_speed": 0.0
  },
  "layout": "taskbar",
  "appearance": {
    "style": "light",
    "accent": "blue",
    "wallpaper": "beach"
  }
}
```

### rooms.json

For schools, explained step by step: [goldfish-os.de/config/rooms/](https://goldfish-os.de/config/rooms/)
([German](https://goldfish-os.de/de/config/rooms/)).

The school's rooms and their printers. The installer always asks for the room as free
text; without the file, printers are found in the network automatically (cups-browsed,
driverless IPP). With it, the installer shows its rooms as information ("Preconfigured
rooms: lab, test, r204") above the question; a typed room of the list gets its
printers, any other valid name is accepted as another room. A device gets only the
printers of its room (a room not in the list gets `default_printers`); while the file
lists printers, automatic discovery is off. Each printer must support driverless
printing (IPP Everywhere, AirPrint, Mopria; nearly every network printer since about
2015): it is set up with `lpadmin -m everywhere`, which asks the printer for its
capabilities, so it must be reachable; the device retries an unreachable printer with
growing pauses. A printer can belong to several rooms.

A printer without a fixed IP address can be named by its Bonjour (mDNS) host name, for
example `ipp://hp-lehrerzimmer.local/ipp/print`: the device resolves `.local` names
with Avahi (nss-mdns), so CUPS reaches the printer at whatever address it has. The
host name is the name the printer announces itself, on its network status page or
printout, not always the longer label Windows or print dialogs show; mDNS works only
within one network segment (not across a router or VLAN). The VM test sets up one test
printer by such a name. The configuration editor builds the address from what is typed:
a name without a dot becomes `ipp://NAME.local/ipp/print`, a name with dots or an IP
address `ipp://HOST/ipp/print`, and a complete `ipp://` or `ipps://` address is kept;
it shows the address it writes.

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `rooms[].name` | text | the room as in `device.json`: letters a-z and digits; unique | required |
| `rooms[].printers` | list of printer names | the room's printers, the first is the default printer; each must be in `printers` | no printer |
| `printers[].name` | text | queue name: letters, digits, `-`, `_`, `.`; unique | required |
| `printers[].uri` | text | `ipp://` or `ipps://` address (IP address or `.local` name) of the printer | required |
| `printers[].description` | text | name shown in print dialogs | the queue name |
| `printers[].location` | text | location shown in print dialogs | empty |
| `default_printers` | list of printer names | the printers of a device whose room is not in `rooms` | no printer |
| `only_released_printers` | true or false | `true`: only the printers of this file are used, also while it lists none (then no network printer at all); *Nur freigegebene Drucker* on the page *Räume* in *Device setup* of the school server | `false` |

Other keys in a room are ignored rather than refused, so that a later version can add
to a room without breaking older devices; everywhere else unknown keys are refused.
`device.json` (or the kernel arguments) still installs unattended, whether its room is
in the list or not. A file with rooms but without `printers` shows its rooms in the installer and
leaves automatic printer discovery on; once it lists printers, or with
`only_released_printers`, discovery is off on every
device, also in a room without printers (that room then has none).

**Only released printers.** Any device in the network can announce itself as a printer,
also a pupil's laptop, and then gets what people print. On the school server, *Device
setup*, page *Räume*, has the switch *Nur freigegebene Drucker* (off by default), looks for
the printers in the network, releases them and assigns them to rooms. The list is this
file; the devices get it with the other settings, new ones after pairing, and keep it while
the server is off. Without a school server, write the printers into `rooms.json`.
While discovery is off, print dialogs show no other network printers either: they ask Avahi
themselves, so `goldfish-printer-filter.service` drops the announcements of printers before
Avahi receives them. Everything else in the network is still found, and printers at a USB
port too. A printer is released by its IP address, which must therefore stay the same
(reserve it in the router); a `.local` name works too, but every device in the network can
answer for it. Only IPv4 is searched, the filter covers IPv6 as well.

<!-- example: rooms.json -->
```json
{
  "version": 1,
  "rooms": [
    { "name": "r204", "printers": ["Room-204", "Staff-Room"] },
    { "name": "r205", "printers": ["Room-204"] },
    { "name": "library" }
  ],
  "printers": [
    {
      "name": "Room-204",
      "uri": "ipp://192.168.10.25/ipp/print",
      "description": "Printer in room 204",
      "location": "Room 204"
    },
    {
      "name": "Staff-Room",
      "uri": "ipps://printer-staff.school.example/ipp/print",
      "description": "Printer in the staff room",
      "location": "Staff room"
    }
  ],
  "default_printers": ["Staff-Room"]
}
```

### netdrives.json

For schools, explained step by step: [goldfish-os.de/config/netdrives/](https://goldfish-os.de/config/netdrives/)
([German](https://goldfish-os.de/de/config/netdrives/)).

Network drives for the sign-in window "Meine Dateien" ([My files](#my-files-network-drives-optional)):
stored as `/etc/goldfish/config/netdrives.json` (readable for everyone), where the window
reads it at the start of the session. `services` lists the servers, each with its
drives. Without it: no network drives, and nothing of *Meine Dateien* starts or shows.

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `services[].name` | text | the server's name in the window | required |
| `services[].domain` | text | the Windows domain for the sign-in (letters, digits, `.`, `-`) | none |
| `services[].drives[].name` | text | the drive's name, also in Files; `{user}` is replaced by the user name given at sign-in, e.g. `{ "name": "{user}", "url": "smb://server.school.example/{user}$" }` (cleaned of control characters, `/` and `\`, at most 64 characters) | required |
| `services[].drives[].url` | text | `smb://`, `dav://` or `davs://` address; `{user}` is replaced by the user name given at sign-in | required |
| `services[].drives[].personal` | `true` or `false` | `true` marks the person's own drive, which keeps their *Darstellung* in `.goldfish.json` (at most one drive; the school server's own folder is marked by itself) | `false` |

A `url` has no spaces (write `%20`), no user name before the server and no `?` or `#`;
the services' names differ. A share name ending in `$` (`smb://server/{user}$`) is a
hidden Windows share, often a user's home folder shared under the user's name. The checks are the same as those of *Meine Dateien*
(`goldfish-netdrives --check`), so that a file the device accepts is also used.

<!-- example: netdrives.json -->
```json
{
  "version": 1,
  "services": [
    {
      "name": "School server",
      "domain": "SCHOOL",
      "drives": [
        { "name": "My files", "url": "smb://server.school.example/{user}$", "personal": true },
        { "name": "Shared", "url": "smb://server.school.example/shared" }
      ]
    },
    {
      "name": "School cloud",
      "drives": [
        { "name": "Cloud", "url": "davs://cloud.school.example/remote.php/dav/files/{user}/" }
      ]
    }
  ]
}
```

### classroom.json

For schools, explained step by step: [goldfish-os.de/config/classroom/](https://goldfish-os.de/config/classroom/)
([German](https://goldfish-os.de/de/config/classroom/)).

The school key of the [classroom management](#classroom-management-optional), the same
on every stick of the school. Without it the classroom management is off on the
device. **The file holds a secret key: whoever has it can view, control, lock and switch off
every device of the school and block its internet. Keep the stick in a safe place.** A pupil device stores it encrypted with
the admin password (see [classroom management](#classroom-management-optional)).

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `private_key` | text | an Ed25519 private key in OpenSSH's format without a passphrase (the text from `-----BEGIN OPENSSH PRIVATE KEY-----` to `-----END OPENSSH PRIVATE KEY-----`, with `\n` for the line ends); not the example value `generate-me` | required |

Generate it with *Generate key* in the configuration editor (it uses the browser's Web
Crypto API and shows the key's fingerprint, which *Device setup* shows too), or with
OpenSSH:

```sh
ssh-keygen -q -t ed25519 -N "" -C goldfish-classroom -f school-key
python3 -c 'import json; print(json.dumps({"version": 1, "private_key": open("school-key").read()}, indent=2))' > classroom.json
```

A new key replaces the old one on a device when it reads the stick (installation or
the page *USB stick*); until then the device can be reached only with the old key.

<!-- example: classroom.json -->
```json
{
  "version": 1,
  "private_key": "generate-me"
}
```


### server.json

For schools, explained step by step: [goldfish-os.de/config/server/](https://goldfish-os.de/config/server/)
([German](https://goldfish-os.de/de/config/server/)).

The pairing key of the school server, the same on every stick of the school. The device
named in `server` takes the role *Schulserver* by itself (at first start and after *Read
from stick*; the switch in *Device setup*, stored as `server` in `device.json`, overrides
it). Every other device with the key finds the school server by mDNS and pairs with it:
both sides prove the key with HMAC-SHA256 over nonces and the server's certificate
fingerprint, without sending it. Without `server` the school server is the device with the switch *Schulserver* on.
If two school servers prove the key, the device pairs with neither. If the server is not there yet, the device tries again at every boot and
update check. Without the file a device pairs only in *Device setup* with the server's
main password. **The file holds a secret: whoever has it can pair with the school server
or pose as it. Keep the stick in a safe place.** The device stores it readable by root
only; the server never hands it out.

| Key | Type | Allowed | Default |
| --- | --- | --- | --- |
| `key` | text | 32 random bytes in base64 (44 characters ending in `=`); not the example value `generate-me` | required |
| `server` | text | the device name of the school server, room and number with a hyphen, for example `r12-01` | none |

Generate the key with *Generate key* in the configuration editor, or:

```sh
openssl rand -base64 32
```

<!-- example: server.json -->
```json
{
  "version": 1,
  "key": "generate-me",
  "server": "r12-01"
}
```

#### Caches

A device with `"cache": true` in `device.json` (switch *Updates zwischenspeichern* on the
page *Server* of Device setup) keeps the system image and the apps for the other devices,
typically one per room, with or without a school server. Switching it on pulls two
containers, pinned by digest in the image ([versions](#school-server-optional)): zot, a
pull-through cache of the image's registry, and nginx, which serves the cache on port 47111
(HTTPS, private networks only) and caches the app sources: Flathub, FlatPark and every other
source in your school's app list (summary files are always fetched from the origin,
everything else is kept). A source that does not sign its apps is the exception: every device
loads from it directly, because only the connection to the source protects such an app.
The cache knows a source from its own app list, so it needs the same `apps.json` as the
other devices. The data lies in
`/var/cache/goldfish-server/`; switching the role off stops the containers and keeps it.

A device uses only caches it knows by their certificate fingerprint. In a school with a
school server these are the caches the admin approved there: a new cache appears on the page
*Server* of the school server's Device setup with its code and the button *Freigeben*, and the
paired devices get it only after that, whatever else announces itself in the network. After a
change to another school server the caches are approved there once again. Without a school
server a device finds them by the key proof of `server.json`, or is paired with one in Device
setup. It uses the
cache of its own room first, then the others, then the internet: bootc gets them as
mirrors (`/etc/containers/registries.conf.d/50-goldfish-cache.conf`), and before each app
installation and update `goldfish-apps` points the remotes of the app sources to the
first cache that answers. Port 47111 has a certificate of its own that is no CA and is
valid only for the cache's names and addresses. The device checks that (one certificate, no
CA, TLS servers only, no other name), puts exactly that certificate
into its trust anchors and removes it again when it stops using the cache. Only the app
sources and the image go through a cache. Apps with Flatpak *extra-data* (files an app
downloads at installation from its publisher, such as FlatPark's Marmota Office and Concat from GitHub) get
them through the cache too: the cache fetches each file once from its publisher and keeps
it only if its size and SHA-256 match (it asks only the publishers of the apps in
`config/flatpaks.list` and of the apps that your school added and
that the cache device itself has or is installing); `goldfish-apps` puts it into Flatpak's local
extra-data lookaside before the installation, and Flatpak checks it against the app's
signed commit. Without a cache, or when the cache cannot give a file, the device
downloads it from the publisher as before. So with a cache, the hosts of the extra data
(`github.com`, `release-assets.githubusercontent.com`) must be let through
by the web filter for the cache device.

#### Apps for Android tablets

Schools with tablets run [Guppy](https://github.com/wi-wissen/guppy), "Goldfish for Android
tablets", on them. The school server and the caches serve them too; the design is in
[docs/ANDROID-APPS.md](docs/ANDROID-APPS.md).

- **Cache:** the tablets' apps from F-Droid, from the fixed addresses of `android.json` and
  Guppy's own updates are loaded from the internet once. Nothing has to be set up. Only
  addresses the school's lists name are loaded, and a tablet checks package name and signer
  as if it had loaded the app itself. The web filter must let the cache through to
  `f-droid.org`, `guppy.wi7.net`, `github.com`, `release-assets.githubusercontent.com`
  and the fixed addresses.
- **Versions:** the page *Geräte* shows the version of Guppy and of Android apart, each with its
  update state, and marks a tablet whose Android gets no more security updates.
- **Apps and kiosk:** with *Einstellungen verteilen* switched on, the tablets get
  `android.json` from the page *Tablets* of the app *Schulserver*, one file for the whole
  school.
- **Own apps:** an APK the school may distribute itself is uploaded on the same page. The
  page offers to take it into the list with its signer; a later version must have the same.
  The backup holds the lists, not these APKs.

## Secrets on the disk

A disk taken out of a device gives nothing, if the device has a TPM 2.0: the secrets it
holds are encrypted with a key that never leaves the TPM. Nothing has to be set up,
typed or decided. A device without a TPM 2.0 keeps them as plain files that only root
can read, as before, and works the same.

**What this protects against, and what not.** It protects against a removed disk. It
does not protect against someone who starts the device itself from another medium (the
TPM opens the files for any system started on that device): set a firmware password and
switch off booting from USB, see [Known limits](#known-limits).

| Secret | Without a TPM 2.0 | With a TPM 2.0 |
| --- | --- | --- |
| Wi-Fi connection with its password | `/etc/NetworkManager/system-connections/goldfish-wifi.nmconnection` | `/etc/goldfish/wifi.nmconnection.cred`; at every boot `goldfish-secrets.service` writes it to `/run/NetworkManager/system-connections/` (memory) before NetworkManager starts |
| School key of the classroom management (on a pupil device encrypted with the admin password in both cases) | `/etc/goldfish/config/classroom.json` | `/etc/goldfish/config/classroom.json.cred` |
| School pairing key | `/etc/goldfish/config/server.json` | `/etc/goldfish/config/server.json.cred` |
| The device's token of its pairing | `/var/lib/goldfish/server/pairing.json` | `/var/lib/goldfish/server/pairing.json.cred` |

The two passwords are on a device only as hashes (`/etc/shadow`, the boot menu's
`/boot/grub2/user.cfg`). Not encrypted: what only a school server holds (accounts,
Samba's database, TLS keys, the pupils' files), which is why the school server belongs
in a locked room, and the SSH host key.

- **How.** `systemd-creds encrypt --with-key=tpm2 --tpm2-pcrs=`, systemd's own tool,
  in `goldfish_secrets.py` (`/usr/lib/goldfish/`), which all programs read and write
  these files with. The files are bound to the device's TPM and to nothing else, so
  firmware and system updates and switching Secure Boot change nothing.
  `/usr/libexec/goldfish/goldfish-secrets status`, as root, shows the state of each file.
- **Installation.** On a device with a TPM 2.0 the installer writes the files with
  passwords and keys for the first boot to the new disk only in encrypted form.
  Without one they are plain until the first boot has applied them, which overwrites
  and removes them.
- **Devices that are already installed** are changed over by themselves, at the first
  boot after the update: the plain files are encrypted, overwritten and removed. Blocks of
  the earlier plain files may remain on the disk; for certainty, install the device
  again or change the Wi-Fi password and the keys.
- **If the TPM is lost** (cleared in the firmware settings, which some firmware updates
  also do, or a new main board): the device starts normally, but without Wi-Fi, school
  key and pairing. Sign in as `admin` (that password is not affected), plug in the
  installer stick and press *Apply* on the page *USB stick* of *Device setup*.

## Installer stick

The workflow [`build-stick`](.github/workflows/build-stick.yml) builds two stick images
with [`installer/build-stick.sh`](installer/build-stick.sh), from the same live system
and with the same `GOLDFISH` drive and questions:

| Download | Content | Boot menu | Use it when |
| --- | --- | --- | --- |
| `goldfish-installer-<version>.img.xz.001`, `.002` (full stick: 3.2 GiB to download, 4.1 GiB on the stick, USB stick of 8 GB or more) | the installer and the Goldfish OS image | *Install from this stick* (default), *Install over the network* | the device has no network during the installation, or the network is slow |
| `goldfish-netinstaller-<version>.img.xz` (network stick: one file of 650 MiB, 1.3 GiB on the stick, USB stick of 2 GB or more) | the installer only | *Install over the network* | the device has a cable or the Wi-Fi from `network.json` during the installation; quick to download and to write onto several sticks |

`SHA256SUMS` covers all files of both downloads; a release signs it with the project's key
(`SHA256SUMS.sig`, [`.github/sign-file.sh`](.github/sign-file.sh)). The workflow tests the sticks in
virtual machines: the full stick installs from the stick, unattended; the network stick
installs over the network with the stick pulled after the questions, it refuses a
forced installation from the stick, and it stops before erasing anything when the
registry's host answers with an untrusted certificate (mode `blocked`); a stick marked
for the channel *Test* installs `:testing` (modes `network-testing` and `tpm`). It runs when started by hand (optionally with an
image version; empty means the version of `:latest`) and when the installer changes,
not after every image build: installed devices update themselves.

Releases: a tag with `-alpha`, `-beta` or `-rc` (pushed, or the input `release_tag` of a
manual run) makes a pre-release from the image `:testing` points to at that moment; a tag
without suffix makes the stable release from the input `version`, only by hand on `main`
(see [Update channels](#update-channels)). The image is resolved to its digest, so that
both sticks carry the same one; the version, the digest (on the full stick, which holds
the image) and the channel are in the sticks' `image.env`, the version and digest also in
the release notes. Only when all stick tests have passed
does the job `release` (the only job with write access) check the files (the
`SHA256SUMS` of both builds, each file below 2 GiB, the checksums), create a draft
release from [`installer/release-notes.md`](installer/release-notes.md), upload
`goldfish-netinstaller-<version>.img.xz`, the parts `goldfish-installer-<version>.img.xz.001`,
`.002` and `SHA256SUMS`, download every uploaded file again and compare it with
`SHA256SUMS`, move `:stable` and `:latest` (stable release only), publish it and deploy
the website again, whose install page names the newest releases
([`build/site-releases.py`](build/site-releases.py)). With `dry_run` the draft is checked
and deleted again, and no tag moves. A release for a tag that already has one fails instead of replacing it.

Both sticks have a GPT partition table and boot on x86-64 UEFI, also with Secure Boot
(Fedora's signed shim, GRUB and kernel):

| Partition | Content |
| --- | --- |
| 1 `GOLDFISH`, FAT32, type "Microsoft basic data", 512 MiB | The drive Windows, macOS and Linux show: the folder `examples` (example configuration files and a `README.txt`), the school's configuration files and wallpaper, `inventory.csv` |
| 2 EFI system partition, FAT32 | Boot loader at `EFI/BOOT/BOOTX64.EFI`, boot menu (`EFI/BOOT/grub.cfg`), kernel and initramfs of the installer |
| 3 `GOLDFISH-SYS`, ext4, type "Linux filesystem", sized to its content | The installer's live system (`LiveOS/squashfs.img`), `image.env` and, on the full stick only, the Goldfish OS image as an OCI directory (`oci/`, layers and digests exactly as in the registry) |

Windows gives a drive letter only to the "basic data" partition, so it shows just the
`GOLDFISH` drive; the EFI system partition and the Linux partition get no drive letter
and stay hidden. Windows 10 1703 and later show several partitions of a USB stick. If
the drive is renamed in Windows, the installer still finds it as the stick's first
partition.

The installer is a small Fedora live system ([`installer/Containerfile`](installer/Containerfile),
built from the newest build of the same Fedora release as the image,
the script [`goldfish-installer`](installer/rootfs/usr/libexec/goldfish-installer/goldfish-installer)),
not Goldfish OS itself. It runs from memory, asks on the text console in the language
of the first entry of `LANGUAGES` (German or English) with the keyboard `KEYMAP`, and
installs with `bootc install to-disk`:

1. It checks every configuration file on the stick's top level (also `*.json.txt`, in
   any letter case) and copies them, with the wallpaper `desktop.json` names, into
   memory. It stops before asking or erasing anything if a file cannot be used, with
   one line per problem (file, line, reason): it runs the device's own checks
   (`goldfish_config.py`, copied into the live system when the stick is built), so it
   refuses exactly what the device would refuse. A stick with only the `goldfish.env`
   of version 1 gets a message pointing to the examples. It asks for the main
   password and the admin password if `admin.json` does not have them, and for the Wi-Fi password if `network.json` names a
   network without one.
2. It takes room and number from the kernel arguments `goldfish.room=` and
   `goldfish.number=`, else from `device.json`, else it asks (letters and digits).
3. It chooses the target, always a whole internal disk: never the stick, a USB,
   removable or hot-pluggable disk (Thunderbolt and USB4 enclosures, if the firmware
   marks their ports as external, as the kernel expects), a read-only disk, a memory
   card or a disk below 20 GB. If there is none, it stops without changing anything. If
   there are several, it lists them with model, size and connection (NVMe before SATA
   before eMMC, then by name) and asks for the number of the disk to erase; there is no
   default, also not in an unattended installation. Then it shows the device name and
   the target disk for five seconds; any key cancels.
4. *Install over the network* only: it connects by cable, or without a cable with the
   Wi-Fi from `network.json`, sets the clock from the internet (`chronyd -q`, at most
   about 20 seconds; NTP blocked in the network only means the firmware's clock is
   used), and asks the registry which version the tag of its channel is
   (`IMAGE:latest`, or `IMAGE:testing` for `"updates": "testing"`). If the registry's
   certificate is refused because the clock is wrong, the screen says so. Then it
   checks the registry's hosts and, also on *Install from this stick* if a cable is
   plugged in, the hosts of the app sources (see [School web filter](#school-web-filter)):
   a blocked registry stops the installation before anything is erased, a blocked app
   source is a warning.
5. It appends a line to `inventory.csv` on the stick: `name`, `room`, `number`,
   `mac_wired`, `mac_wireless` (permanent addresses of the built-in cards, USB adapters
   left out), `serial` (from the firmware), `date`, `image_version`. The first line is
   this header; line ends are CRLF; the separator is `;` (what Excel expects in German
   and most other languages), or `,` if the first language is English. The line is
   written before the disk is erased; if the same device is installed again under the
   same name (after a failed attempt, for example), its earlier line is replaced.
   *Install over the network* then shows "You can remove the stick now". That is the
   moment to pull the stick, not earlier: the connection to the registry has been
   checked and the inventory line is on the stick.
6. It erases the disk and installs the image from the stick (*Install from this stick*)
   or the version from step 4 from the registry. The network stick has no image: if
   an installation from the stick is forced with the kernel argument
   `goldfish.source=stick`, it stops at the start with a message and changes nothing. Either way the device follows
   the same tag from the registry afterwards, and the first update check downloads
   nothing if that is still the installed version.
7. It leaves the configuration package (with `device.json` from the answers, on the stick
   of a pre-release with `"updates": "testing"` unless the stick's `device.json` sets
   `updates` itself, and the passwords typed in) in `/var/lib/goldfish/setup/` for the first boot.
8. *Install from this stick* restarts as soon as the stick is pulled (or on Enter);
   *Install over the network* restarts by itself.

If something fails, the screen says so, the log is saved on the stick as
`goldfish-install.log` if the stick is still there, and Enter starts again. The kernel
argument `goldfish.karg=ARG` (repeatable) passes a kernel argument to the installed
system.

The compressed full stick is larger than 2 GiB, the limit for a file attached to a
GitHub release, because the image layers on it are already compressed. The workflow
therefore cuts `goldfish-installer-<version>.img.xz` into parts of 1900 MiB
(`.img.xz.001`, `.002`, ...); the network stick stays one file,
`goldfish-netinstaller-<version>.img.xz` (the workflow fails if it reaches 2 GiB). The
`SHA256SUMS` file lists the parts, the joined file and the network stick. To join the
parts: on Windows
`copy /b goldfish-installer-<version>.img.xz.001 + goldfish-installer-<version>.img.xz.002 goldfish-installer-<version>.img.xz`
(or open the `.001` file with 7-Zip), on Linux and macOS `cat goldfish-installer-<version>.img.xz.0* > goldfish-installer-<version>.img.xz`.
To check the download, run `sha256sum -c --ignore-missing SHA256SUMS` in the
download folder on Linux; it checks whichever of the listed files are there (the parts,
and the joined file once it exists). On Windows, compare the output of
`certutil -hashfile goldfish-installer-<version>.img.xz SHA256` after joining (or of
the network stick's file) with its line in `SHA256SUMS`.
Rufus (in DD mode), balenaEtcher and Fedora Media Writer write the `.img.xz` directly.

The Wi-Fi connection uses WPA personal (`key-mgmt=wpa-psk`), with which NetworkManager
also uses WPA3 (SAE) when the Wi-Fi card supports it, so WPA2, mixed WPA2/WPA3 and
WPA3-only networks work; the password has 8 to 63 characters in every case.

Where the installer stick differs from the specification:

- The release file is cut into parts below 2 GiB (`.img.xz.001`, ...), because the
  compressed image does not fit into one release file.
- There is a second download, the network stick `goldfish-netinstaller-<version>.img.xz`:
  the same installer without the image, with only the entry *Install over the network*
  (maintainer's decision of 12 December 2026). The specification names one stick.
- `inventory.csv` has a header line and uses `;` as separator (`,` for English), so
  that Excel opens it in columns; the specification only names the fields.
- The boot menu entry accepts `goldfish.karg=ARG` (repeatable), a kernel argument for
  the installed system; the VM test uses it for a serial console.
- With more than one internal disk the installer asks which one to erase (the
  specification assumes one internal disk).
- The settings are a package of JSON files, one per topic, instead of one
  `goldfish.env` (version 2 of the configuration, maintainer's decision of
  16 December 2026); a hidden Wi-Fi, apps, pointer speeds, rooms with their printers and
  network drives can be set per stick.

Design notes:

- *A stick that boots Goldfish OS itself and installs from it* was considered and left
  for later. bootc needs the image as container layers, not the unpacked live system,
  but the layers can sit in a containers-storage inside the same squashfs as the live
  system (osbuild's [ISO image types](https://osbuild.org/docs/developer-guide/projects/image-builder/advanced/bootc/isos/)
  with `--bootc-installer-payload-ref`; Bazzite ships its installer this way).
  Measured on the image of 12 December 2026, the second copy costs about 12 MB in
  that squashfs, because mksquashfs stores identical files once (2,492 MB without it,
  2,504 MB with it). The full stick would shrink by about 0.6 GB and still need
  splitting, and *Install over the network* would need about 3.5 to 4 GB of RAM to run
  the whole system from memory, so version 1 keeps the small live system.

## Design notes

- **Image layers and the size of an update** (examined on 13 December
  2026). The base image from Fedora comes in about 65 layers; the build adds its own.
  A device downloads only the layers it does not have yet. Until 12 December 2026 the
  whole build was one layer, and it grew from 48 MB (2026.12.12.10) to 364 MB
  (2026.12.12.11, compressed sizes in the registry) when the initramfs was built again
  for the boot screen watermark. Its parts, measured on 2026.12.13.7: the initramfs
  249 MB (already compressed, so it stays 248 MB in the layer), the RPM database 80 MB
  (27 MB compressed), Firefox's profile in the home template 100 MB (62 MB compressed;
  uBlock Origin's filter lists alone are about 45 MB of it) and about 36 MB of the rest.
  The initramfs is the same in every build as long as the base image, the packages and
  `config/` stay the same; the RPM database and the Firefox profile change in every
  build. So the build now has three layers: all build steps, then the initramfs
  (`build/initramfs.sh`, with fixed file times), then os-release with the version
  (629 bytes). Measured: from 2026.12.13.14 to 2026.12.13.15 (same base image, changes
  in the Firefox policy, a new extension and the lid setting) a device downloads two
  layers, 117.7 MB, instead of about 365 MB before; the initramfs layer (248 MB) has the
  same digest in both builds.
  A base image update changes some of Fedora's layers as well (from 2026.12.12.11 to
  2026.12.13.7: 23 layers, about 1 GB) and brings a new kernel, so the initramfs layer
  is new then too.
  `bootc-base-imagectl rechunk` (Fedora's tool to cut an image into layers by RPM
  package, with timestamps set to zero) was evaluated from its documentation and not
  adopted: it puts files that belong to no package, like the initramfs, the RPM database
  and the home template, together into the remaining layers, so those would still change
  in every build; it replaces all of Fedora's layers with new ones, so every device
  would download the whole image (about 2.5 GB) once after the switch; and it needs a
  privileged container with write access to the container storage in the workflow. The
  Silverblue image does not contain it (it is part of `fedora-bootc`). Not tried in
  a build.
- **Firefox from Flathub instead of the RPM** (maintainer's decision of 13 December
  2026, after a trial on a branch). Firefox is `org.mozilla.firefox` from Flathub, the
  first entry of `config/flatpaks.list`, so it updates itself with the other apps
  (`goldfish-apps-update.timer`) instead of waiting for a new image. The image has no
  Firefox RPM: `build/20-remove-packages.sh` removes Fedora's `firefox` and
  `firefox-langpacks`, and `build/75-firefox.sh` fails the build if the RPM comes back
  (for example as a dependency); the VM test checks `rpm -q firefox` on the device.
  Taskbar, start menu and the default browser for `http`, `https` and HTML name the
  Flatpak's `org.mozilla.firefox.desktop`.
  - *Policy:* the Flatpak reads `/app/etc/firefox/policies/policies.json` from its
    extension point `org.mozilla.firefox.systemconfig`; `goldfish-apply-setup` writes
    the image's policy with the device's bookmarks from the installer stick to
    `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json`
    (root:root 644, not writable by `guest`) at the first boot, after *Device setup*
    and at every boot (`goldfish-firefox-policy.service`). The VM test checks the
    file, that Firefox in `guest`'s sandbox reads it, and the bookmarks in the
    toolbar. There is no guard against a policy from `guest`'s own Flatpak
    installation (maintainer's decision, see Known limits).
  - *Profile:* a build stage (`build/firefox-profile.sh`) installs the current Flathub
    build into a scratch Flatpak installation, runs it once headless with the
    Flatpak's directories, and the profile goes into the home template as before. It
    then sets the file times of the profile to 0, as the image stores them, and starts
    Firefox once more: otherwise Firefox registered all add-ons again at the first
    start on a device, and the first new tab after each boot was English.
  - *Language packs:* they come with the Flatpak (`org.mozilla.firefox.Locale`,
    `/app/share/runtime/langpack/<language>/`, as distribution add-ons). Because
    `ExtensionSettings` blocks every add-on it does not name, the build adds
    `langpack-<language>@firefox.mozilla.org` with `installation_mode` `allowed`.
    After a Flathub update Firefox installs the new language pack from the Flatpak
    into the profile by itself; tested by installing an older Flathub commit,
    making a profile with it and updating (VM test 20i).
  - *Before the apps are installed* at the first boot a device has no browser: the
    taskbar and start menu show no Firefox, and a link cannot be opened (VM test 20e).
  - *Size* (measured in the trial's VM test against main of the same day; the full VM
    test of the switch measured 2,495 MB downloaded and 6,276 MB on the disk): the image is only
    19 MB smaller in the registry (3.105 instead of 3.124 GB compressed), because
    Fedora's base layers still contain the RPM (366 MB uncompressed) and the build can
    only delete it in its own layer; on the disk the system takes about 44 MB less
    (the device keeps the base layers too). The first boot downloads about 240 MB more
    (2.49 instead of 2.25 GB: Firefox and the Freedesktop 25.08 runtime, which no
    other app of the list needs) and the Flatpak apps use about 455 MB more disk.

## Known limits

- **Printers announced by anyone.** Any device in the network can announce a printer,
  and the devices create a print queue for it. To accept only the school's printers,
  list their addresses in `config/printer-discovery.conf`.
- **ArcMenu download.** The start menu is downloaded from extensions.gnome.org at build
  time, pinned by version and checksum. If that site no longer offers the pinned
  version, the build fails until `build/50-desktop.sh` names a newer one.
- **Booting from another stick.** All protection ends if someone starts the computer
  from their own USB stick, including the encryption of the
  [secrets on the disk](#secrets-on-the-disk). Set a firmware (BIOS/UEFI) password and switch off booting
  from USB in the firmware settings of every device.
- **Boot screen in the VM test.** The Goldfish watermark is checked in the initramfs,
  but the test does not take a screenshot of the boot screen: it starts without the
  kernel options that show it.

- **Translate button on English pages.** Firefox offers no translation of English pages
  by itself, but with a German interface the translate button still appears in the
  address bar of an English page; pressing it offers German. Firefox has no setting that
  hides the button for one language only. The alternatives are to switch translations
  off completely (`browser.translations.enable`) or to hide the button for all languages
  with `userChrome.css`; the maintainer decides.
- **Firefox killed or crashed.** When Firefox is closed normally it deletes cookies,
  history and site data at once. When it is killed or crashes, the data stays in the
  profile until Firefox starts the next time (it is deleted then, before any page is
  shown) or until the reset of the home folder. The tabs do not come back.
- **Firefox policy in the running session.** Flatpak, by design, prefers an extension
  in the user's own installation (`~/.local/share/flatpak/extension`, or a directory
  named by `FLATPAK_USER_DIR`) to the system's. A user of `guest` who knows how can
  therefore start Firefox with a policy of their own (for example without the blocked
  extensions or `about:config`) for the running session. It is gone at the next boot,
  like everything in the home folder. By the maintainer's decision there is no guard
  against it: `guest` may install Flatpaks for itself anyway and could just as well
  run another browser. With the Firefox RPM this way did not exist. The VM test
  records whether such an extension takes effect (`firefox-policy-user-extension.txt`)
  but does not fail on it.
- **No browser before the first-boot download.** Firefox is one of the apps installed
  at the first boot (the first one of the list). Until it is installed, the taskbar and
  start menu show no Firefox and a link cannot be opened (VM test 20e). The same holds
  for a device updated from an image with the Firefox RPM: after the reboot into the
  new image, Firefox is back once `goldfish-apps` has installed the Flatpak (the old
  `/etc/firefox/policies/policies.json` stays on such a device but is no longer read).
- **Word layout.** The VM test checks that Marmota Office uses the replacement fonts for
  Aptos, Calibri and Arial; whether a document keeps exactly the layout it has in Word
  can only be checked at the school, with real documents.
- **Closed laptops.** A laptop closed on battery sleeps and does not download updates.
  A laptop closed on the charger stays on (and warm, as with the school's current
  setup): GNOME and logind do not suspend it. Whether its panel switches off at once
  depends on the laptop; otherwise GNOME blanks it after the idle time. The VM has no
  lid, so this is checked on a real laptop (test plan, "At school").
- **First boot downloads the apps.** Every device downloads its apps and their runtimes
  from Flathub at the first boot: about 2.5 GB, which take about 6.3 GB on the disk
  (VM test of 13 December 2026 with Firefox from Flathub, `first-boot-size.txt` and `flatpak-sizes.txt` of the
  run). A class of 30 devices switched on for the first time at once loads about 75 GB
  through the school's line. The runtimes are chosen by the apps' developers, so fewer
  are not possible without changing the app list: the list needs GNOME 50 and 51, so
  both GNOME runtimes, both Freedesktop runtimes (25.08 and 26.08), their graphics
  drivers (each also in the `-extra` variant that the codecs extension needs, about
  1.9 GB on the disk together) and both codecs extensions. After the first boot the
  disk of the VM (32 GB) had 13.8 GB in use; the installer's minimum of 20 GB leaves
  room for one more image version (updates) and the shared account's files.

## Repository layout

| Path | Content |
| --- | --- |
| `Containerfile` | Starts from `quay.io/fedora/fedora-silverblue:45`, runs the build steps, then `bootc container lint --fatal-warnings` |
| `build/` | Build steps, run in order by `build/build.sh` |
| `config/` | Everything a school changes: `school.env`, `signing/` (public keys of the image signature), `packages.list`, `flatpaks.list`, `flatpak-overrides/`, `mimeapps.list`, `firefox/`, `flatpakrefs/`, `lid-switch.conf`, wallpaper, `dconf/` (desktop defaults, locks, taskbar and start menu apps, the two layouts), `home-template/`, `downloads-note/`, `printer-discovery.conf` |
| `system/` | Systemd units, scripts and tools shipped in the image |
| `netdrives/` | Optional part *My files* (network drives), installed by `build/85-netdrives.sh` |
| `branding/` | Logo files |
| `docs/SPEC.md` | Specification |
| `.github/workflows/` | Image build, VM test (scripts in `.github/test-vm/`), installer sticks and releases (`build-stick.yml`, tests in `.github/test-stick/`), website |
| `installer/` | Installer stick: live system, stick layout, release notes template |
| `site/` | Website |

## Changing config/

See also [For a forking school](#for-a-forking-school).

- Apps: one Flathub ID or `.flatpakref` URL per line in `config/flatpaks.list`; the build
  fails if an entry does not exist. For a `.flatpakref` URL, put a copy of the file under
  the same name in `config/flatpakrefs/`; devices install from that copy. Taskbar and start menu apps are in
  `config/dconf/local.d/20-goldfish-apps`.
- Firefox: uBlock Origin's regional filter list must match `LANGUAGES` (for `de`:
  `DEU-0`); the build fails and names the missing list otherwise. The list tokens are
  the keys of uBlock Origin's `assets.json`. The Unhook switches are in
  `config/firefox/extension-settings.json`.
- Marmota Office needs no settings here: it follows the system language and brings its
  replacement fonts. What it may access is in `config/flatpak-overrides/net.wi7.MarmotaOffice`;
  the file types it opens are in `config/mimeapps.list`.
- The wallpaper selection (in every image; the device's default in `desktop.json`
  `appearance.wallpaper`, and *Darstellung*): the pictures in
  `config/wallpapers/` (JPEG or PNG, at most 3840x2160 is enough; larger ones are scaled
  down), each with a line in the table of `config/WALLPAPER-CREDITS.md`, which also gives
  its German and English name and its place in the window; the build fails for a picture
  without one. The device's own wallpaper is always offered first.
- Concat: its language is `"locale"` in
  `config/home-template/.var/app/app.concat.editor/config/app.concat.editor/settings.json`
  (`de`; it does not follow `LANGUAGES`).

## Building locally

With Podman in the repository directory:

```
podman build -t localhost/goldfish-os:dev .
```

The build needs the public keys in `config/signing/`. A local build carries the version `dev`.

## Licence and credits

Copyright (C) 2026 Julian Dorn

This program is free software: you can redistribute it and/or modify it under the terms
of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version. This program is
distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even
the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License for more details.

From version 2 on, Goldfish OS is licensed under the
[GNU General Public License, version 3 or any later version](LICENSE) (GPL-3.0-or-later),
so that schools that change it give their changes back. Releases up to v1.0-rc6 were
published under the Apache License 2.0 and stay so. The build workflow is based on the
Universal Blue [image-template](https://github.com/ublue-os/image-template) (Apache-2.0).
The wallpapers are photos under the licences of their sources, not under the GPL; the
credits are in [config/WALLPAPER-CREDITS.md](config/WALLPAPER-CREDITS.md).
The German nouns for first passwords on the school server come from
[dys2p/wordlists-de](https://github.com/dys2p/wordlists-de) (CC0 1.0), see
[server/words/LICENSE.md](server/words/LICENSE.md).
The "apps" icon of Device setup (`goldfish-apps-symbolic`) comes from the GNOME
[Icon Development Kit](https://gitlab.gnome.org/Teams/Design/icon-development-kit) (CC0-1.0);
its door icon (`goldfish-door-symbolic`) is the project's own, under the project's licence.
