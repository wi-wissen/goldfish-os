# Goldfish OS – Specification v1

Dec 12, 2026 · @Julian Dorn

## Purpose and principles

Goldfish OS is a ready-made Linux system for school computers that forgets everything a user did as soon as the machine restarts. It is built for teachers' PCs and pupils' laptops that are shared by many people, have no personal accounts, and are looked after by a teacher in spare time.

The project is public on GitHub at `wi-wissen/goldfish-os`. Other schools fork it, change a handful of configuration files, and get their own image.

Design rules, in order of priority:

1. **Set up once, then forget.** No server at the school, no domain, no per-device maintenance.
2. **Every device is identical.** One image, built centrally; a device differs only in its name and its local secrets.
3. **A restart fixes it.** The user session returns to a known state at every boot.
4. **Readable by a computer science teacher.** The system is described in a Containerfile and plain configuration files, with no special-purpose language.
5. **Nothing secret in the repository.** Passwords and Wi-Fi credentials live on the installer stick and on the device only.
6. **Language is a setting.** A fork sets its languages, keyboard and time zone in one file; the reference configuration is German with English installed. Repository, README and this specification are in English.

## Scope of version 1

Version 1 is a working bridge solution for one school: about 8 desktop PCs in teachers' preparation rooms and 17 laptops used by pupils, all in the existing school network.

Version 1 delivers:

- A bootable container image (bootc) based on Fedora with GNOME, built by GitHub Actions and published on the GitHub Container Registry.
- An installer USB stick that asks for room and device number and then installs unattended.
- A shared account that logs in automatically and is reset at every boot, plus a password-protected admin account.
- A Windows-like desktop: taskbar, start menu on the Super key, minimise and maximise buttons, own wallpaper.
- Firefox with uBlock Origin and Unhook preconfigured, LibreOffice with the tabbed interface, Microsoft-compatible replacement fonts.
- A fixed set of everyday apps (listed under Image contents).
- Updates that download in the background after boot and become active at the next restart, with the running version visible on the device.
- A logo and a public project website in English and German.

Not part of version 1: scheduled rebuilds, a local image cache inside the school, classroom monitoring, a second office suite, image signing.

## Architecture

The system has three moving parts: a build on GitHub, an installer stick, and the devices, which pull updates directly from the registry.

```
On GitHub:   repository (Containerfile, config/) --push--> GitHub Actions --image--> ghcr.io (goldfish-os:latest)
                                                              |                            |
                                                       installer image             updates after boot
                                                              v                            v
At school:                                          installer stick --first install--> school device
                                                    (room, number,                     - system image (read-only, identical)
                                                     Wi-Fi, admin password)            - device state (name, Wi-Fi, admin)
                                                                                       - home of schule (rebuilt at every boot)
```

A device holds three kinds of data. The system image is read-only and replaced as a whole by an update. The device state (name, Wi-Fi connection, admin account) is written once by the installer and survives updates. The home directory of the shared account is rebuilt at every boot.

The school network needs nothing from the project: devices get their address from the existing DHCP server and reach GitHub over the internet connection. No server, switch or DHCP setting at the school is changed.

## Repository layout and school configuration

Everything a school changes lives in `config/`; everything else is identical for all forks. The build workflows start from the Universal Blue `image-template` (Apache-2.0). *Changed on 17 Dec 2026 (maintainer's decision):* from version 2 on, Goldfish OS is licensed under GPL-3.0-or-later, so that forks give their changes back; releases up to v1.0-rc6 were published under Apache-2.0 and stay so.

```
goldfish-os/
├── Containerfile            # FROM quay.io/fedora/fedora-silverblue:45, then build/*.sh
├── build/                   # build steps called from the Containerfile
├── config/                  # the only directory a forking school edits
│   ├── school.env           # language, keyboard, time zone, image name, update interval
│   ├── packages.list        # RPM packages added to the image
│   ├── flatpaks.list        # apps installed on first boot
│   ├── wallpaper.jpg        # desktop background, plus WALLPAPER-CREDITS.md
│   ├── firefox/policies.json
│   ├── dconf/               # desktop defaults and locks
│   └── home-template/       # copied into the shared user's home at every boot
├── system/                  # systemd units, scripts and tools shipped in the image
├── installer/               # kickstart, boot menu, stick image build
├── branding/                # logo files
├── site/                    # project website (GitHub Pages), en and de
├── docs/SPEC.md             # this specification
├── README.md
└── .github/workflows/       # build-image, test-vm, build-stick, deploy-site
```

| File | What a school sets there |
| --- | --- |
| `config/school.env` | `OS_NAME` (shown in Settings and Device Info), `LANGUAGES=de,en` (the first entry is the system language), `KEYMAP=de`, `TIMEZONE=Europe/Berlin`, `WALLPAPER=wallpaper.jpg`, `IMAGE=ghcr.io/wi-wissen/goldfish-os`, `UPDATE_INTERVAL=3h`, `UPDATE_RANDOM_DELAY=2h`, `APPS_UPDATE_RANDOM_DELAY=2h` |
| `config/packages.list` | RPM packages, one per line |
| `config/flatpaks.list` | One app per line: a Flathub app ID, or the URL of a .flatpakref file for an app from another source |
| `config/firefox/policies.json` | Extensions, start page |
| `config/dconf/` | Taskbar layout, start menu, locked settings |
| `config/home-template/` | Firefox profile with the Unhook switches, LibreOffice profile |
| `config/downloads-note/` | The note in *Downloads* of `schule`, per language: its file name and two texts (with and without network drives) |
| the file named in `WALLPAPER` | The default background picture shipped in the image |

The Fedora release is pinned in the Containerfile. Moving to the next Fedora release is one commit, made after the VM test has passed on a branch.

## Image contents

The image is Fedora Silverblue 45 (GNOME, Wayland) plus the items below. Desktop apps are Flatpaks, from Flathub unless the table names another source, and are installed on the first boot; system parts are RPM packages inside the image.

### Apps

| App | Source and ID | Used for |
| --- | --- | --- |
| Firefox | Flathub `org.mozilla.firefox` (maintainer's decision of 13 Dec: updates itself with the other apps; the base image's RPM is removed) | Web, school cloud, LernSax |
| Files (Nautilus) | in the base image (RPM) | File manager, USB sticks, BitLocker sticks |
| Terminal (Ptyxis) | in the base image (RPM) | Command line |
| LibreOffice | Flathub `org.libreoffice.LibreOffice` | Text, spreadsheets, slides; opens and saves Microsoft formats |
| Document Viewer (Papers) | Flathub `org.gnome.Papers` | Reading PDFs |
| PDF Arranger | Flathub `com.github.jeromerobert.pdfarranger` | Merging, splitting and reordering PDF pages |
| Image Viewer (Loupe) | Flathub `org.gnome.Loupe` | Viewing pictures, simple cropping and rotating |
| Video Player (Showtime) | Flathub `org.gnome.Showtime` | Video files; the Flathub build brings the codecs for MP4, MKV, H.264 and H.265 |
| Concat | FlatPark `app.concat.editor` | Video editing: cutting on several tracks, titles, transitions, export; a Flatpak override gives it access to the home folder |
| Sound Recorder | Flathub `org.gnome.SoundRecorder` | Recording with the microphone, for example for audio dramas |
| Parabolic | Flathub `org.nickvision.tubeconverter` | Downloading web videos for lessons |
| Document Scanner | Flathub `org.gnome.SimpleScan` | Scanning on network and USB scanners |
| Calculator | Flathub `org.gnome.Calculator` | Calculator |
| Text Editor | Flathub `org.gnome.TextEditor` | Plain text files |
| Secrets | Flathub `org.gnome.World.Secrets` | Password manager for KeePass databases (`.kdbx`), opened from a USB stick or the cloud |
| Resources | Flathub `net.nokyan.Resources` | Task manager: running apps, CPU, memory |
| Impression | Flathub `io.gitlab.adhami3310.Impression` | Writing image files to USB sticks, for example the installer |
| LocalSend | Flathub `org.localsend.localsend_app` | Sending files between nearby devices and phones; the firewall opens port 53317 for it; shows other devices the device name instead of a random alias |
| Network Displays | Flathub `org.gnome.NetworkDisplays` | Sending the screen to Miracast and Chromecast projectors |
| Connections | Flathub `org.gnome.Connections` | Remote desktop client (RDP and VNC), for example to reach a Windows server of the school (maintainer's decision) |
| Device Info | own tool in the image | Device name, running version, update state |

All apps are available in both accounts.

The build fails if an ID in `flatpaks.list` cannot be resolved at its source. GNOME Software, GNOME Tour and the first-run setup are removed, so no store and no welcome dialogs appear.

### Language

Language, keyboard and time zone are settings in `config/school.env`. The build reads `LANGUAGES` and installs the matching language packs and dictionaries, so a fork in another country changes one line.

- The first entry of `LANGUAGES` is the system language; every further entry is installed and selectable in Settings.
- For each listed language the image carries the language packs for GNOME, Firefox and LibreOffice and a spell-checking dictionary; Flatpak apps are configured for the same list.
- Goldfish's own texts (installer questions, update notification, Device Info) exist in English and German and follow the system language.
- The reference configuration is `LANGUAGES=de,en`, `KEYMAP=de`, `TIMEZONE=Europe/Berlin`.

### Desktop

- GNOME with **Dash to Panel**: one taskbar at the bottom with app icons and system tray area.
- **ArcMenu** as start menu; the Super (Windows) key opens it.
- Window buttons: minimise, maximise, close.
- Theme **adw-gtk3** for GTK 3 apps (RPM `adw-gtk3-theme` and Flathub `org.gtk.Gtk3theme.adw-gtk3`), light appearance.
- Wallpaper from `config/wallpaper.jpg`, set as default and locked; a wallpaper.jpg on the installer stick replaces it on the devices installed from that stick.
- No lock screen, no password prompt after screen blanking, hot corner off.
- Laptops: tap-to-click on, natural defaults for lid and battery.
- *Maintainer's instruction of 13 Dec:* closing the lid on external power does not suspend the laptop (`HandleLidSwitchExternalPower=ignore`, in `config/lid-switch.conf`), so that laptops put away closed on the charger overnight still download updates; on battery a closed lid suspends as before.
- *Maintainer's instruction of 15 Dec:* restart and power off (system menu, start menu) act at once, without GNOME's confirmation dialog that counts down 60 seconds (`logout-prompt=false`, for every account); log out too. Ctrl+Alt+Del, which would then log out at once, does nothing.
- Printers are found automatically in the network (CUPS with DNS-SD); a printer added by the admin stays.
- BitLocker USB sticks open in Files after the password prompt.

### Fonts

| Microsoft font | Replacement in the image | Package or source |
| --- | --- | --- |
| Arial, Times New Roman, Courier New | Liberation Sans, Serif, Mono | `liberation-sans-fonts`, `liberation-serif-fonts`, `liberation-mono-fonts` |
| Arial Narrow | Liberation Sans Narrow | `liberation-narrow-fonts` |
| Calibri | Carlito | `google-carlito-fonts` |
| Cambria | Caladea | `google-crosextra-caladea-fonts` |
| Aptos | Intos | release files from [github.com/muglug/intos](https://github.com/muglug/intos) (OFL 1.1), installed to `/usr/share/fonts/intos` |

A fontconfig rule maps Aptos to Intos system-wide. The same mapping is set in LibreOffice's replacement table, because Flatpak apps do not read the host's fontconfig rules. No Microsoft font files are part of the image.

### Firefox

Set through `policies.json`:

- uBlock Origin and Unhook are installed and cannot be removed; uBlock Origin has the German filter list enabled.
- QR Beam is installed and cannot be removed, like uBlock Origin and Unhook: it shows the address of the current page large and as a QR code, for projectors in the classroom.
- *Maintainer's instruction of 13 Dec:* "I still don't care about cookies" (`idcac-pub@guus.ninja`, from addons.mozilla.org) is installed and cannot be removed, like the others: cookies are deleted when Firefox closes, so without it every site would ask for cookie consent again each time. Its button is pinned to the toolbar next to uBlock Origin and Unhook, so that it can be switched off for a site where it breaks the page.
- German interface, English available.
- Clean start page: no sponsored tiles, no recommended stories, no first-run and "what's new" pages.
- Passwords are not offered for saving; telemetry and the default-browser question are off.
- Firefox never saves passwords, payment cards or addresses; cookies, site data, history, form data and cache are deleted when Firefox is closed; English pages get no translation offer; the new tab page has no shortcuts and nothing sponsored; the default search engine is DuckDuckGo with centred results, no ads, no reminders and the search terms sent by POST (maintainer's instructions of 12 Dec).
- After the review of stage 4 (decision of 13 Dec during implementation, recorded for the maintainer's confirmation): no extensions besides those of the policy can be installed (`ExtensionSettings` `"*"` blocked; Firefox's built-in new tab page is allowed by name), and `about:config` is blocked. A crash or a killed Firefox does not bring back the tabs (session restore after a crash is off); closing the last window quits Firefox without asking.
- Bookmarks come from `desktop.json` of the configuration package on the installer stick (see "The GOLDFISH partition") and appear in the bookmarks toolbar. Without bookmarks the toolbar stays hidden.
- *Maintainer's instruction of 13 Dec:* the bookmarks toolbar is shown only on the start and new tab page (`DisplayBookmarksToolbar` `newtab`), not on other pages; without bookmarks it stays hidden as before. The account (sign-in/sync) button is removed from the toolbar (`DisableAccounts`; there is no sync on a shared account without password).

Unhook's switches come from the Firefox profile in `home-template`:

| On | Off |
| --- | --- |
| Hide Home Feed, Hide Video Sidebar, Hide End Screen Feed, Hide End Screen Cards, Hide Shorts, Hide Comments, Hide Mixes, Hide Merch/Tickets/Offers, Hide Notifications, Hide Inapt Search Results, Hide More from YouTube, Hide Subscriptions, Disable Autoplay, Disable Annotations | Hide Video Info (with Buttons Bar, Channel, Description), Hide Top Header, Hide Explore/Trending |

### LibreOffice

- Interface **Tabbed** in Writer, Calc and Impress.
  - *Maintainer's instruction of 13 Dec:* the tabbed bar has the neutral dialog colour, not LibreOffice's module colour (blue Writer, green Calc, orange Impress): `NotebookbarColorTransparency` 255 in the profile. Icon theme (Colibre) and the tabbed interface stay as they are.
  - *Maintainer's request of 14 Dec:* Impress shows no classic toolbar below the tabbed bar (the Drawing toolbar, and the Text Formatting toolbar while text is edited), after checking that their tools are in the tabbed bar.
- New documents are saved in OpenDocument format; a Word, Excel or PowerPoint file keeps its format when saved.
- German interface and spell-checking, English available.
- Aptos is replaced by Intos; Calibri and Cambria by Carlito and Caladea.
- These settings are part of the LibreOffice profile in `home-template`.

## Accounts and reset at boot

A device has two accounts, and only one of them keeps anything.

| Account | Login | Rights | Home directory |
| --- | --- | --- | --- |
| `schule` | automatic, no password | none: no sudo, no software installation | deleted and rebuilt at every boot |
| `admin` | password from the installer stick | full (member of `wheel`) | kept |

The root account is locked.

- *Security fix of 13 Dec (decision during implementation, recorded for the maintainer's confirmation):* `schule` cannot give itself a password or change accounts (polkit denies AccountsService's password, user administration and login option actions), and the reset at boot restores its account: a password hash is locked again, extra groups are removed, home directory and shell are reset. SSH is not enabled.
- *Changed on 18 Dec 2026 (maintainer's decision):* the login screen. After logging out it lists *Schule*, and a click signs the shared account in without a password (Fedora's GDM PAM stack lets users listed in `/etc/security/sepermit.conf` in without a password while SELinux is enforcing; su, the text console and SSH still refuse `schule`, whose password field is `*`). No countdown that signs `schule` in by itself. Per device (`device.json` `"login"`, Device setup): at the start `schule` logs in automatically (default) or the login screen is shown. The login screen has a round power button left of the accessibility button whose menu opens upwards with *Ausschalten* and *Neu starten* (a small GNOME Shell extension that runs only there; changed on 18 Dec 2026 from two text buttons, maintainer's feedback), and the power key powers off there instead of suspending. A school may add further local accounts as admin (Settings → Users); they appear on the login screen and need their password; they are neither reset nor locked down like `schule`.

**Reset.** A systemd service runs before the login screen starts. It deletes `/var/home/schule` and copies `/usr/share/goldfish/home-template` in its place. The home directory lives on the disk, so large downloads do not fill the memory. The template is part of the image, so a changed Firefox or LibreOffice setting reaches every device with the next update.

*Added on 17 Dec 2026 (maintainer's request):* only *Downloads* remains among the standard folders of `schule`. Documents, Music, Desktop, Templates, Public (and Projects) point to the home directory itself, which xdg-user-dirs treats as switched off, so no such folder is created and Files shows only *Downloads*; Pictures and Videos point to *Downloads*, so that screenshots and screen recordings land in *Downloads* (in GNOME Shell's fixed subfolders *Bildschirmfotos* and *Bildschirmaufzeichnungen*; *maintainer's request of 17 Dec 2026*); `admin` keeps all of them. *Downloads* holds a short note for pupils that sorts before ordinary file names (a name starting with punctuation and a digit still comes first), in the system language: the folder is emptied at every restart; work to keep belongs on the network drive (*Meine Dateien*, mentioned only if the device has `netdrives.json`) or on a USB stick or in a cloud. The texts are in `config/downloads-note/`. *Added on 17 Dec 2026 (maintainer's request):* for `schule` the home folder is labelled *Lokaler Ordner* (English *Local folder*) instead of *Persönlicher Ordner*, everywhere a pupil sees it (Files, the file dialogs), to tell it apart from the network drives of *Meine Dateien*; done with gettext's language fallback (a variant `de@goldfish` holding only this label, first in `LANGUAGE`), without changing GNOME's catalogs.

**What a restart removes:** downloads, documents, browser history and logins, app settings, anything a user installed for themselves.

**What stays:** the system, the device name, the Wi-Fi connection, printers set up by the admin, the admin's home directory.

**Admin tools** in the `admin` account:

- *Device setup*: shows the device's whole configuration package, one page per topic (device, network, apps, desktop, rooms, network drives; secrets are never shown). Room (from the list of `rooms.json` or typed), number, Wi-Fi, admin password, bookmarks, wallpaper and the teacher PC switch (*Lehrerrechner*, version 3) can be changed; apps, rooms with their printers and network drives are shown read-only and change with the files on a stick: *Read from stick* applies the configuration files of an installer stick (all but `device.json`) after the admin password; topics without a file on the stick stay as they are, and *Reset* (school key: *Remove*) on a page removes that topic's settings from the device. In the shared account *Device setup* asks for the admin password before it shows anything.
- *Update now*: checks for a new image and downloads it immediately.

## Optional feature: My files (network drives)

*Scope addition approved by the maintainer on 16 Dec 2026; optional, off without its configuration file.*

In the shared account a pupil or teacher signs in once to get their network drives: the home and exchange shares of the school server (SMB) or a WebDAV cloud (LernSax, Nextcloud).

- **Configuration:** `netdrives.json` of the configuration package (stick, *Read from stick*), kept as `/etc/goldfish/config/netdrives.json`, an object with `"version": 1` and `services`, a list of services (*technical note, 17 Dec 2026:* the bare list of services of the files before 2.0-rc2 is still read, without being documented for users): `name`, optional `domain` (SMB only; without it a user may type `DOMAIN\name`), `drives` with `name` and `url` (`smb://`, `dav://`, `davs://`; `{user}` is replaced by the typed username). If the file is missing, empty or invalid, nothing starts or shows: no window, no indicator, no menu entry; an invalid file gives one line in the journal.
- **Sign-in window** at the start of the session of `schule` (not `admin`): username, password, the service (buttons for two or three, a list from four), *Anmelden* and *Ohne Anmeldung weiter*. A failure keeps the window open and says why (wrong username or password, server not reachable, untrusted certificate). All drives of the service are mounted with the one username and password; if one of several fails, the others stay and a notification names it.
- **Mounting** with GIO/gvfs, as in Files: the drives appear in Files and in the file dialogs (also of the LibreOffice Flatpak), each with a bookmark under its name. The password is never saved (no keyring entry), logged or passed on a command line. Certificate checks are never skipped.
- **Indicator** next to the clock: green dot and username when signed in, a click shows the drives, *Dateien öffnen* and *Abmelden* (unmounts all drives of the tool; with a file still open it says so and offers to disconnect anyway); grey dot and *Gast* otherwise, a click opens the window again. A small GNOME Shell extension shipped in the image draws it from what the tool reports over D-Bus, so it shows nothing while the tool does not run.
- **Self-contained** in `netdrives/`, installed by `build/85-netdrives.sh`; an image without it drops that directory, the step and one `COPY` line.
- **LocalSend** announces itself as "username (device name)" while someone is signed in, and as the device name again after *Abmelden*; a running LocalSend is restarted for it (it reads its name only at start).
- Not part of this step: automatic sign-out when idle or when the screen blanks; a forgotten sign-out lasts until *Abmelden* or the next restart.

## Version 3 feature: Classroom management

*Scope addition decided by the maintainer for version 3; optional, off without its configuration file. Stage 1 of it is built and described here; it does not change "Not part of version 1" for version 1.*

The app *Klassenraum* shows the devices of its room and locks their screens.

- **Configuration:** `classroom.json` of the configuration package holds one Ed25519 private key for the whole school (OpenSSH format, no passphrase), in plain form like the admin password in `admin.json`; the configuration editor generates it with the browser's Web Crypto API, or `ssh-keygen` does. A device stores it readable by root only; `schule` can never read it. Protecting it against a removed disk is not a goal. Without the file nothing runs: no service, no announcement, no app in the menu. *Read from stick* replaces or removes it like the other files.
- **Teacher PC:** `"role": "teacher"` in `device.json`, or the switch *Lehrerrechner* in *Device setup*. *Read from stick* applies a role only if the stick's `device.json` sets one. A teacher PC is not announced and not shown in the app.
- **Who may use the key:** standard polkit, nothing of the project's own. The app is unprivileged and starts a root helper with `pkexec`. On a teacher PC the polkit rule lets the local active session use it without a password; on every other device polkit asks for the admin password every time, with nothing remembered.
- **Pupil side:** a root service announces the device with mDNS (`_goldfish-classroom._tcp`, TXT room and seat), holds the lock state and starts a capture agent as `schule` only while a controlling device is connected (pictures through GNOME's ScreenCast interface: a small picture only when the screen changed, at most one a second; the large view described below). Controlling devices connect through OpenSSH on port 47100 (private networks only): only the school key is accepted, the session is forced to a relay to the root service, and every forwarding is off; the device proves its name with a host certificate signed by the school key. A Shell extension shows the lock cover *Bildschirm ist gesperrt* and one indicator *Fernansicht aktiv* while a controlling device is connected, in place of GNOME's own recording dot.
- **App:** tiles of the room's devices with picture and name, sorted by seat; lock and unlock for all and for one device (right click or menu); a click opens the large view (*Ansehen*, with *Steuern*); a notification and a mark for a device that is new or was restarted; a tile without a picture says why.
- **Self-contained** in `classroom/`, installed by `build/86-classroom.sh`.
- **Documentation:** the page of `classroom.json` in the configuration docs (with the key generator in its editor), the website page *Klassenraum* (`site/classroom/`, English and German: what it does, the three steps to set it up, what the pupils see), the README section and the checklist for a hardware test, `docs/TESTING-HARDWARE.md`.
- Not part of stage 1: remote mouse and keyboard (*Steuern*), switching devices on, off or restarting, blocking the internet or network drives, a "raise hand" function (*Melden*), any server. The maintainer has decided that version 3 also gets the large view with remote control and the power, internet block, drive lock and *Melden* functions; they were added as their own stages and are described below.
- **Large view and remote control** (built after stage 1): a click on a tile opens the large view (*Ansehen*) of the device's primary monitor at full resolution, scaled by the app, with arrows to the previous and next seat and the lock button. *Steuern* (a toggle beside *Ansehen*) sends the app window's keyboard and mouse to the device; it is offered only while the device is unlocked, locking ends it, and leaving the page or switching back releases every held key. Protocol: RFB 3.8 (Raw, Tight with JPEG, DesktopSize, QEMU extended key events) through a second SSH connection with the school key (`view watch` or `view control` as the forced command's argument), handed to the capture agent as a file descriptor; the pupil side opens no port of its own and `schule` cannot open the view socket. Each large view is capped at 1 Mbit/s in four steps (JPEG quality, pictures a second, half resolution at the last step), recovering after a few seconds of calm; only changed 64x64 tiles are sent. In *Ansehen* input is dropped on the pupil side; in *Steuern* it goes to Mutter's RemoteDesktop session linked to the ScreenCast session. The pupil's taskbar shows an orange *Fernsteuerung aktiv* instead of *Fernansicht aktiv* while controlled; GNOME's own screen-sharing indicator with its stop button is hidden then, as the recording dot is. Not built: opening a device in another VNC app, a video encoder.
- **Power, internet block, drive lock, Melden (stage 2):** in the app, the header bar's menu *Geräte* (all devices: *Alle einschalten*, *Alle neu starten*, *Alle ausschalten*, switches *Internet gesperrt* and *Laufwerke gesperrt*, *Alle Meldungen entfernen*) and the tile's menu (one device, after *Ansehen*, *Steuern*, *Sperren*, *Entsperren*); the large view's menu offers the same for its device. Commands go through the same authenticated SSH channel to the root service. Restart and switch off ask in the app and start `reboot.target` or `poweroff.target` with `systemctl start --job-mode=replace-irreversibly` (past logind, whose inhibitors would hold it up and which since systemd 257 refuses `--check-inhibitors=no` even to root without a polkit rule). Switching on is Wake-on-LAN: the root helper keeps room, seat and wired MAC addresses of every device it was connected to in `/var/lib/goldfish-classroom/devices.json`; known devices that are off get a tile with *Einschalten*; NetworkManager's default for wired connections is `ethernet.wake-on-lan` magic, and the firmware must allow it. The internet block is a firewalld policy (HOST to ANY, REJECT, local networks accepted, IPv4 and IPv6) shipped disabled and enabled in the runtime configuration only, so a restart lifts it; open connections are ended (`ss -K`), and the service puts the block back after a reload of firewalld. The drive lock is a property that *Meine Dateien* follows: drives of the configured servers are disconnected and signing in is refused. While a room switch is on, the app applies it again to a device that comes back, with a notification. *Melden*: the pupil raises one of seven signs from the indicator's menu, also while controlled (only `schule`, only while connected); the app shows it on the tile with its order number; the teacher removes one or all. The pupil sees the blocks in the taskbar. Blocks and signs live in memory and end with a restart.

## Installer stick

One USB stick installs every device: boot from it, answer two questions, and the rest runs unattended. GitHub Actions builds the stick as a single file, `goldfish-installer-<version>.img`, which is written to a USB stick with Rufus, balenaEtcher or Fedora Media Writer.

*Maintainer's instruction of 12 December 2026:* there are two downloads: the full stick as described here, and a small network stick, `goldfish-netinstaller-<version>.img.xz` (one file, below 2 GiB), with the same installer and `GOLDFISH` partition but without the image, whose boot menu offers only *Install over the network*.

### The GOLDFISH partition

The stick carries a small FAT32 partition named `GOLDFISH` that Windows, macOS and Linux show as a normal drive. It holds the school's configuration and collects the inventory.

*Changed on 16 December 2026 (configuration version 2, maintainer's decision):* the settings are no longer one `goldfish.env` but a **configuration package**: one JSON file per topic, all optional (a missing file means the default, or the feature is off), plain files at the top level of the drive, unknown files ignored, each object file with `"version": 1`. Earlier sticks with `goldfish.env` are not read by the new installer; devices installed with them convert their settings once, automatically, at the first boot of the new image, without any change in behaviour. *Technical note (17 Dec 2026, maintainer's decision):* this conversion is not explained in the user documentation (README user sections, website); it stays in the code, its test and one sentence of the release notes. *Technical note (17 Dec 2026):* each image carries the label `io.github.wi-wissen.goldfish-os.config-version`, the file format it reads; the installer refuses, before erasing anything, an image whose number is lower than the format it writes. The number rises only with a breaking change of the format, so an older stick keeps working with newer images.

| File | Content | Without it |
| --- | --- | --- |
| `device.json` | room and number of one device | the installer asks |
| `network.json` | Wi-Fi name, its password, hidden or not; kept on the device without the password, which only the Wi-Fi connection holds (root only) (*changed on 17 Dec 2026, maintainer's decision: the Wi-Fi password moved here from `secrets.json`*) | network cable only; without the password the installer asks |
| `admin.json` | the admin password; never stored on the device beyond the account and the boot menu, never shown or logged (*changed on 17 Dec 2026, maintainer's decision: replaces `secrets.json`*) | the installer asks |
| `apps.json` | Flatpak IDs and `.flatpakref` sources added to or removed from the image's app list, or a list replacing it | the image's list (`config/flatpaks.list`) |
| `desktop.json` | Firefox bookmarks, the wallpaper (a picture next to the file), pointer speeds (override `TOUCHPAD_SPEED`/`MOUSE_SPEED` of `school.env`) | no bookmarks, the image's wallpaper, the school's speeds |
| `rooms.json` | the school's rooms (the installer shows them as information above the room question; the room is typed, and any other valid name is another room; *maintainer's decision of 17 Dec 2026: no numbered list*) and their printers (driverless IPP; a room not in the list gets `default_printers`); while it lists printers, automatic printer discovery is off (a file with rooms only leaves it on); unknown keys in a room are ignored so that later versions can add to rooms (*changed on 17 Dec 2026, maintainer's decision: replaces `printers.json`*) | the room is typed; automatic printer discovery |
| `netdrives.json` | network drives for the sign-in window "Meine Dateien" (see "Optional feature: My files"); checked with the same rules as that window | no network drives, the window does not start |
| `inventory.csv` | one line per installed device: name, room, number, MAC addresses (wired, wireless), serial number, date, image version | |

The partition ships with a folder `examples` holding one example of each file. The installer checks every file before it erases anything and names file, line and reason of each problem. The files without passwords are kept on the device in `/etc/goldfish/config/` in the same format. The full schema is in the README ("The configuration package") and on the website's configuration page.

### Boot menu

| Entry | Image comes from | Stick |
| --- | --- | --- |
| Install from this stick (default) | the stick | stays plugged in until the copy has finished |
| Install over the network | the container registry | can be removed as soon as the questions are answered |

The network entry loads the installer into memory. It uses a wired connection when there is one and otherwise joins the Wi-Fi from `network.json`.

### Questions and device name

1. **Room**, for example `204`, `vr1` or `laptop`.
2. **Number**, for example `07`.

The device name is `<room>-<number>` in lower case, for example `vr1-03` or `laptop-07`. The installer shows the name and the target disk for five seconds, appends the inventory line to the stick, and then erases the internal disk and installs.

Both answers can be passed as kernel arguments (`goldfish.room=`, `goldfish.number=`), which makes the installation fully unattended for the automated test.

### After the installation

1. The device restarts from its own disk and logs in as `schule`.
2. A first-boot service connects to the network and installs the apps from `flatpaks.list`; a notification shows progress.
3. The device is ready. From then on, apps update themselves daily in the background.

Target hardware is x86-64 with UEFI. The installer always uses the whole internal disk.

## Updates and versions

A new image exists only when the maintainer builds one; devices fetch it after their next boot and switch to it at the following restart.

### Building

- The image is built on every push to `main` and on a manual run of the workflow. There is no scheduled build.
- Each build gets the version `YYYY.MM.DD.N` and is pushed as `ghcr.io/wi-wissen/goldfish-os:latest` and under its version tag.
- Version, build date and Git commit are written to `/usr/lib/os-release` and to the image labels.

### On the device

1. Two minutes after boot, and then every three hours, the device asks the registry for a newer image. The check transfers a few kilobytes.
2. A newer image is downloaded in the background and staged with `bootc upgrade`.
3. The user sees the notification "Update bereit – bitte neu starten" ("Update ready – please restart").
4. The next restart boots the new version. The device never restarts by itself.

The previous version stays on the disk and can be chosen in the boot menu. bootc's own timer, which would restart the machine automatically, is disabled.

*Maintainer's instruction of 12 December 2026:* downloads are spread, so that a school with many devices on one internet line does not download everything at the same moment. The image download (step 2) and the daily app update each wait a random time of up to 30 minutes (`UPDATE_RANDOM_DELAY`, `APPS_UPDATE_RANDOM_DELAY` in `school.env`); the check in step 1 still runs within minutes after boot and only reads the image's manifest. The first installation of the apps is not delayed. Device Info has a button "Check for updates now" ("Jetzt nach Updates suchen") that starts the image update and the app update at once, in both accounts and without a password, and shows the result. A second press within five minutes starts nothing and says when the next check is possible.

### Seeing the version

- **Settings → About** shows "Goldfish OS" with the version.
- **Device Info** (in the start menu, both accounts) shows device name, running version, build date, time of the last update check, and whether an update is waiting for a restart; its button "Check for updates now" checks and downloads at once.

To confirm a rollout, compare the version in Device Info with the latest build on GitHub.

## Project website and logo

The project has a public page on GitHub Pages that explains Goldfish OS the way an operating system presents itself: one clear promise, a screenshot, and a download.

- **Languages:** English at `/`, German at `/de/`. A first-time visitor whose browser language is German is forwarded to `/de/`; a language switch on every page overrides this and the choice is remembered.
- **Technology:** static HTML and CSS in `site/`, no build step, deployed by a GitHub Actions workflow. Each language version links to the other with `hreflang`.
- **Sections:** hero with logo and the sentence "The school computer that forgets"; how it works in three steps (build, install from the stick, restart resets); what is included; screenshots of the desktop; how a school forks and adapts it; download of the installer and link to the repository.
- **Logo:** a goldfish mark and the wordmark "Goldfish OS", kept in `branding/` as SVG (colour, single colour, horizontal lockup, dark variant) with PNG favicons. The same mark is the system logo in Settings → About and the icon of Device Info.
- **Tone:** friendly and plain, written for teachers; technical detail lives in the README.

## Implementation stages

The work runs in eight stages; each ends with a check that must pass before the next one starts.

| Stage | Delivers | Done when |
| --- | --- | --- |
| 1. Build | Repository from the template, Containerfile on Fedora Silverblue 45, workflow that pushes to ghcr.io | A push to `main` produces a public image with version tag; `bootc container lint` passes |
| 2. System behaviour | Accounts, reset service, update timer, Device Info, Update now, Device setup | In a VM booted from the image: a file created as `schule` is gone after a restart; a newer image is staged and active after the next restart; Device Info shows the right version |
| 3. Desktop and language | Dash to Panel, ArcMenu on Super, window buttons, theme, wallpaper, German with English, fonts | Screenshots from the VM show the German desktop; `fc-match Aptos` returns Intos, `fc-match Calibri` returns Carlito |
| 4. Apps | First-boot app installation, Firefox policies and profile, LibreOffice profile | All apps from the list start; Video Player plays an MP4 (H.264), an MKV (H.265) and a WebM test file; Concat opens a test video and exports it; Firefox shows both extensions with the Unhook switches set; a test document with Aptos, Calibri and Arial keeps its page breaks in LibreOffice; two or three LibreOffice icon-theme screenshots are ready for the maintainer to choose from |
| 5. Installer stick, offline | Stick image with GOLDFISH partition, questions, inventory, install from the stick | The automated VM test installs unattended and boots into the desktop; on Windows 11 the GOLDFISH drive appears after flashing and the configuration files are editable |
| 6. Installer stick, network | Second boot entry, installer in memory, Wi-Fi from `network.json` | The VM installs from the registry with the stick image detached after the questions; a real laptop installs over Wi-Fi |
| 7. Website and logo | `site/` in English and German, logo files in `branding/` | The page is live on GitHub Pages; a German browser lands on `/de/`; the logo shows in Settings → About |
| 8. Release 1.0 | README with install guide, tagged release with the installer image attached | A person who has not seen the project installs a device by following the README |

Stages 2 to 4 are tested in a virtual machine started by the `test-vm` workflow, so they need no hardware.

## Test plan

Testing happens in three places: automatically on GitHub, at home on one machine, and at school on the real network.

### Automated on GitHub

- Every build: image lint, every entry in flatpaks.list resolves, version fields are set.
- `test-vm`: boots the image in a virtual machine, logs in, checks the reset, checks that a staged update becomes active, takes desktop screenshots as build artefacts.
- `build-stick`: builds the installer image and runs an unattended installation in a virtual machine with `goldfish.room=test goldfish.number=01`.

### At home

- [ ] Flash the installer image on Windows; the GOLDFISH drive appears; add the configuration files.
- [ ] Install in a virtual machine or on a spare PC from the stick; the two questions appear; the device name is correct.
- [ ] `inventory.csv` on the stick has a line for the device.
- [ ] Desktop is German; taskbar, start menu on the Super key and wallpaper are right.
- [ ] Firefox, LibreOffice and every app from the list start.
- [ ] Create a file, restart, the file is gone.
- [ ] Push a small change, wait for the build, restart twice; Device Info shows the new version.

### At school

- [ ] One PC on cable: install from the stick, network comes up by DHCP.
- [ ] One PC on cable: install over the network with the stick removed after the questions.
- [ ] One laptop: install over Wi-Fi; if it does not start downloading, install from the stick.
- [ ] The laptop joins the Wi-Fi after the first boot and installs the apps.
- [ ] Printers appear and a test page prints.
- [ ] HDMI output to a screen or projector works; try Network Displays with one of the new projectors.
- [ ] Sound Recorder records from the laptop microphone; Concat cuts and exports a short video on a laptop.
- [ ] A BitLocker USB stick opens after the password prompt.
- [ ] A laptop on the charger stays on with the lid closed (the panel goes dark) and suspends with the lid closed on battery.
- [ ] A Word file from a Windows machine opens in LibreOffice with the same page breaks.
- [ ] Roll out to the remaining devices and file `inventory.csv`.

## References

- [Universal Blue image-template](https://github.com/ublue-os/image-template): starting point for the build and disk-image workflows
- [bootc: accessing registries and offline updates](https://www.mankier.com/7/bootc-registries-and-offline): registry configuration and mirrors
- [bootc-upgrade manual page](https://mankier.com/8/bootc-upgrade): staging and applying updates
- [Red Hat installer boot options](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/install-debug_boot_options): `rd.live.ram` for running the installer from memory
- [Dash to Panel](https://extensions.gnome.org/extension/1160/dash-to-panel/): taskbar extension
- [adw-gtk3](https://github.com/lassekongo83/adw-gtk3): GTK 3 theme and its Flatpak variant
- [Intos](https://github.com/muglug/intos): metric-compatible replacement for Aptos
- [Flatpak desktop integration](https://docs.flatpak.org/en/latest/desktop-integration.html): how Flatpak apps see host fonts
- [Mozilla policy templates](https://mozilla.github.io/policy-templates): Firefox `policies.json` reference
- [Flathub](https://flathub.org): source of the desktop apps
- [FlatPark](https://flatpark.org/apps/app.concat.editor/): source of the Concat package
- [Pexels licence](https://www.pexels.com/license/): terms for the wallpaper photo
