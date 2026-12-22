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

- GNOME with **Dash to Panel**: one taskbar at the bottom with app icons and system tray area. *Technical note (19 Dec 2026, maintainer's decision):* app icons 32 px in the 48 px panel (`appicon-padding=8`, the start button's inset), a small dot under each running app (`DOTS`, size 3), the focused and the hovered app with a rounded highlight (radius 8).
- **ArcMenu** as start menu; the Super (Windows) key opens it. *Maintainer's decision of 20 Dec 2026:* the start button shows GNOME's symbol for all apps (nine dots, `view-app-grid-symbolic`), the same as the dock's button for all apps; the taskbar groups the windows of an app into one icon and shows window previews on hover (`group-apps`, `show-window-previews`, set explicitly).
- Window buttons: minimise, maximise, close.
- Theme **adw-gtk3** for GTK 3 apps (RPM `adw-gtk3-theme` and Flathub `org.gtk.Gtk3theme.adw-gtk3`), light appearance.
- Wallpaper from `config/wallpaper.jpg`, set as default and locked; a wallpaper.jpg on the installer stick replaces it on the devices installed from that stick. *Added on 20 Dec 2026:* a person signed in through *Meine Dateien* with a personal drive may choose another one of the school's selection (see "Appearance of a signed-in person").
- No lock screen, no password prompt after screen blanking, hot corner off.
- Laptops: tap-to-click on, natural defaults for lid and battery.
- *Maintainer's instruction of 13 Dec:* closing the lid on external power does not suspend the laptop (`HandleLidSwitchExternalPower=ignore`, in `config/lid-switch.conf`), so that laptops put away closed on the charger overnight still download updates; on battery a closed lid suspends as before.
- *Maintainer's instruction of 15 Dec:* restart and power off (system menu, start menu) act at once, without GNOME's confirmation dialog that counts down 60 seconds (`logout-prompt=false`, for every account); log out too. Ctrl+Alt+Del, which would then log out at once, does nothing.
- Printers are found automatically in the network (CUPS with DNS-SD); a printer added by the admin stays.
- BitLocker USB sticks open in Files after the password prompt.
- *Maintainer's decision of 20 Dec 2026:* two layouts of the shared account's desktop, without brand names: **Taskbar** (German "Taskleiste"; the default, as above) and **Dock** (German "Dock"). The school chooses the layout per device with `layout` in `desktop.json` (`"taskbar"` or `"dock"`); *Device setup* changes it on its page *Desktop* (German label "Anordnung"). It takes effect at the next start (written at boot, before the login); a signed-in person's own choice in *Darstellung* is switched live (see "Appearance of a signed-in person").
  - Dock: GNOME's plain top bar; **Dash to Dock** always visible at the bottom, centred, with the same pinned apps as the taskbar, a dot under each running app, the button for all apps at the left end, the trash and mounted removable drives at the right end after the separator; window buttons on the left (close, minimise, maximise); natural scroll direction for mouse and touchpad; hot corner off (the overview opens with the Super key and the button at the top left); Dash to Panel and ArcMenu off. *Maintainer's decision of 21 Dec 2026:* **Blur my Shell** (only in the dock layout) puts a static blur (a blurred, darkened copy of the wallpaper, no live blur) behind the dock and the top bar; the top bar turns GNOME's solid black when a window touches it; nothing else is blurred.
  - One fixed workspace in both layouts (21 Dec 2026): no virtual desktops for the shared account (mutter `dynamic-workspaces` off, `num-workspaces` 1, locked for `schule`); the overview stays.
  - Several monitors (21 Dec 2026): the taskbar as Windows 11 by default, a taskbar with start button and clock on every monitor, each showing the apps of all monitors (Dash to Panel `multi-monitors`, `isolate-monitors` off; ArcMenu `multi-monitor`). The dock as GNOME and macOS by default: one dock on the primary monitor; GNOME's top bar is only on the primary monitor (stock GNOME).
  - Alt+Tab goes through the windows with a preview of each in both layouts (Super+Tab through the apps); maintainer's decision of 21 Dec 2026.
  - In both layouts: **Tiling Assistant** (Ubuntu's maintained extension, https://github.com/ubuntu/Tiling-Assistant; its popup that offers a second window after tiling only in the taskbar) and **GNOME Sushi** (the space bar shows a preview in Files).
  - Packages: Dash to Dock, Blur my Shell, Tiling Assistant and Sushi are Fedora RPMs (`gnome-shell-extension-dash-to-dock`, `gnome-shell-extension-blur-my-shell`, `gnome-shell-extension-tiling-assistant`, `sushi`). The settings that differ are `config/dconf/layouts/taskbar` and `dock`. A signed-in person can choose their own in the school server's *Darstellung*.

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

- *Device setup*: shows the device's whole configuration package, one page per topic (device, network, apps, desktop, rooms, network drives; secrets are never shown). Room (from the list of `rooms.json` or typed), number, Wi-Fi, admin password, bookmarks (own page *Lesezeichen*), layout, style, accent colour, wallpaper, pointer speeds and the teacher PC switch (*Lehrerrechner*, version 3) can be changed; the page *Desktop* uses the pickers of the window *Darstellung* (see "Appearance of a signed-in person"); apps, rooms with their printers and network drives are shown read-only (except which network drive is the personal one, switch *Persönlich*) and change with the files on a stick: the page *USB stick* (*USB-Stick*, below the other pages; *maintainer's decision of 20 Dec 2026*, replacing the button *Vom Stick einlesen*) shows the plugged-in installer stick (name, size) and one switch per configuration file on it, all on at first, and follows plugging the stick in and out; without a stick it shows only *Kein USB-Stick*. Its *Apply* (*Übernehmen*) applies the files switched on (never the device name of `device.json`); only these are checked, so a faulty file switched off does not block the others; `admin.json` cannot be switched off while the device has no admin account. Topics switched off or without a file on the stick stay as they are, and *Reset* (school key: *Remove*) on a page removes that topic's settings from the device. In the shared account *Device setup* asks for the admin password before it shows anything.
- *Update now*: checks for a new image and downloads it immediately.

## Optional feature: My files (network drives)

*Scope addition approved by the maintainer on 16 Dec 2026; optional, off without its configuration file.*

In the shared account a pupil or teacher signs in once to get their network drives: the home and exchange shares of the school server (SMB) or a WebDAV cloud (LernSax, Nextcloud).

- **Configuration:** `netdrives.json` of the configuration package (stick, page *USB stick* of *Device setup*), kept as `/etc/goldfish/config/netdrives.json`, an object with `"version": 1` and `services`, a list of services (*technical note, 17 Dec 2026:* the bare list of services of the files before 2.0-rc2 is still read, without being documented for users): `name`, optional `domain` (SMB only; without it a user may type `DOMAIN\name`), `drives` with `name` and `url` (`smb://`, `dav://`, `davs://`; `{user}` is replaced by the typed username, in `name` too, *added on 21 Dec 2026*: a name made so is cleaned of control characters and `/` `\`, cut to 64 characters, and never refuses the drive). If the file is missing, empty or invalid, nothing starts or shows: no window, no indicator, no menu entry; an invalid file gives one line in the journal.
- **Sign-in window** at the start of the session of `schule` (not `admin`): username, password, the service (buttons for two or three, a list from four), *Anmelden* and *Ohne Anmeldung weiter*. A failure keeps the window open and says why (wrong username or password, server not reachable, untrusted certificate). All drives of the service are mounted with the one username and password; if one of several fails, the others stay and a notification names it.
- **Mounting** with GIO/gvfs, as in Files: the drives appear in Files and in the file dialogs (also of the LibreOffice Flatpak), each exactly once under its configured name (a gvfs remote volume monitor of `netdrives/` names the mounts of the signed-in person and gives each an eject button; no bookmarks; *changed on 21 Dec 2026*); server names in the addresses are read in lower case. The password is never saved (no keyring entry), logged or passed on a command line. Certificate checks are never skipped.
- **Indicator** next to the clock: green dot and username when signed in, a click shows the drives, *Dateien öffnen* and *Abmelden* (unmounts all drives of the tool; with a file still open it says so and offers to disconnect anyway); grey dot and *Gast* otherwise, a click opens the window again. A small GNOME Shell extension shipped in the image draws it from what the tool reports over D-Bus, so it shows nothing while the tool does not run.
- **Self-contained** in `netdrives/`, installed by `build/85-netdrives.sh`; an image without it drops that directory, the step and one `COPY` line.
- **LocalSend** announces itself as "username (device name)" while someone is signed in, and as the device name again after *Abmelden*; a running LocalSend is restarted for it (it reads its name only at start).
- Not part of this step: automatic sign-out when idle or when the screen blanks; a forgotten sign-out lasts until *Abmelden* or the next restart.

## Version 3 feature: Classroom management

*Scope addition decided by the maintainer for version 3; optional, off without its configuration file. Stage 1 of it is built and described here; it does not change "Not part of version 1" for version 1.*

The app *Klassenraum* shows the devices of its room and locks their screens.

- **Configuration:** `classroom.json` of the configuration package holds one Ed25519 private key for the whole school (OpenSSH format, no passphrase), in plain form like the admin password in `admin.json`; the configuration editor generates it with the browser's Web Crypto API, or `ssh-keygen` does. A device stores it readable by root only; `schule` can never read it. On a device with a TPM 2.0 it is stored encrypted (see "Secrets on the disk"; *changed on 19 Dec 2026, maintainer's decision:* before, protecting it against a removed disk was not a goal). Without the file nothing runs: no service, no announcement, no app in the menu. The page *USB stick* of *Device setup* replaces it like the other files; *Remove* on the page *Device* removes it.
- **Teacher PC:** `"role": "teacher"` in `device.json`, or the switch *Lehrerrechner* in *Device setup*. The page *USB stick* applies a role only if the stick's `device.json` sets one. A teacher PC is not announced and not shown in the app.
- **Who may use the key:** standard polkit, nothing of the project's own. The app is unprivileged and starts a root helper with `pkexec`. On a teacher PC the polkit rule lets the local active session use it without a password; on every other device polkit asks for the admin password every time, with nothing remembered.
- **Pupil side:** a root service announces the device with mDNS (`_goldfish-classroom._tcp`, TXT room and seat), holds the lock state and starts a capture agent as `schule` only while a controlling device is connected (pictures through GNOME's ScreenCast interface: a small picture only when the screen changed, at most one a second; the large view described below). Controlling devices connect through OpenSSH on port 47100 (private networks only): only the school key is accepted, the session is forced to a relay to the root service, and every forwarding is off; the device proves its name with a host certificate signed by the school key. A Shell extension shows the lock cover *Bildschirm ist gesperrt* and one indicator *Fernansicht aktiv* while a controlling device is connected, in place of GNOME's own recording dot.
- **App:** tiles of the room's devices with picture and name, sorted by seat; lock and unlock for all and for one device (right click or menu); a click opens the large view (*Ansehen*, with *Steuern*); a notification and a mark for a device that is new or was restarted; a tile without a picture says why.
- **Self-contained** in `classroom/`, installed by `build/86-classroom.sh`.
- **Documentation:** the page of `classroom.json` in the configuration docs (with the key generator in its editor), the website page *Klassenraum* (`site/classroom/`, English and German: what it does, the three steps to set it up, what the pupils see), the README section and the checklist for a hardware test, `docs/TESTING-HARDWARE.md`.
- Not part of stage 1: remote mouse and keyboard (*Steuern*), switching devices on, off or restarting, blocking the internet or network drives, a "raise hand" function (*Melden*), any server. The maintainer has decided that version 3 also gets the large view with remote control and the power, internet block, drive lock and *Melden* functions; they were added as their own stages and are described below.
- **Large view and remote control** (built after stage 1): a click on a tile opens the large view (*Ansehen*) of the device's primary monitor at full resolution, scaled by the app, with arrows to the previous and next seat and the lock button. *Steuern* (a toggle beside *Ansehen*) sends the app window's keyboard and mouse to the device; it is offered only while the device is unlocked, locking ends it, and leaving the page or switching back releases every held key. Protocol: RFB 3.8 (Raw, Tight with JPEG, DesktopSize, QEMU extended key events) through a second SSH connection with the school key (`view watch` or `view control` as the forced command's argument), handed to the capture agent as a file descriptor; the pupil side opens no port of its own and `schule` cannot open the view socket. Each large view is capped at 1 Mbit/s in four steps (JPEG quality, pictures a second, half resolution at the last step), recovering after a few seconds of calm; only changed 64x64 tiles are sent. In *Ansehen* input is dropped on the pupil side; in *Steuern* it goes to Mutter's RemoteDesktop session linked to the ScreenCast session. The pupil's taskbar shows an orange *Fernsteuerung aktiv* instead of *Fernansicht aktiv* while controlled; GNOME's own screen-sharing indicator with its stop button is hidden then, as the recording dot is. Not built: opening a device in another VNC app, a video encoder.
- **Power, internet block, drive lock, Melden (stage 2):** in the app, the header bar's menu *Geräte* (all devices: *Alle einschalten*, *Alle neu starten*, *Alle ausschalten*, switches *Internet gesperrt* and *Laufwerke gesperrt*, *Alle Meldungen entfernen*) and the tile's menu (one device, after *Ansehen*, *Steuern*, *Sperren*, *Entsperren*); the large view's menu offers the same for its device. Commands go through the same authenticated SSH channel to the root service. Restart and switch off ask in the app and start `reboot.target` or `poweroff.target` with `systemctl start --job-mode=replace-irreversibly` (past logind, whose inhibitors would hold it up and which since systemd 257 refuses `--check-inhibitors=no` even to root without a polkit rule). Switching on is Wake-on-LAN: the root helper keeps room, seat and wired MAC addresses of every device it was connected to in `/var/lib/goldfish-classroom/devices.json`; known devices that are off get a tile with *Einschalten*; NetworkManager's default for wired connections is `ethernet.wake-on-lan` magic, and the firmware must allow it. The internet block is a firewalld policy (HOST to ANY, REJECT, local networks accepted, IPv4 and IPv6) shipped disabled and enabled in the runtime configuration only, so a restart lifts it; open connections are ended (`ss -K`), and the service puts the block back after a reload of firewalld. The drive lock is a property that *Meine Dateien* follows: drives of the configured servers are disconnected and signing in is refused. While a room switch is on, the app applies it again to a device that comes back, with a notification. *Melden*: the pupil raises one of seven signs from the indicator's menu, also while controlled (only `schule`, only while connected); the app shows it on the tile with its order number; the teacher removes one or all. The pupil sees the blocks in the taskbar. Blocks and signs live in memory and end with a restart.
- **Three switches instead of one drive lock (added on 19 Dec 2026, maintainer's decision):** *Laufwerke gesperrt* is now *Netzlaufwerke gesperrt* (behaviour unchanged), and two switches join it, each for all devices in *Geräte* and for one device in the tile's and the large view's menu. *USB-Sticks gesperrt*: `schule` cannot mount, unlock or format removable storage (USB sticks, external disks, SD cards), and what is mounted is unmounted; a polkit rule in `/run/polkit-1/rules.d` answers "no" (not a question for the admin password) to `schule` for udisks2's actions on a drive that udisks2 reports as removable (detail `drive.removable`), except ejecting and powering off; `admin` and the internal disks are not affected. *Mediengeräte gesperrt*: `schule` cannot open phones, cameras and players that offer files over MTP or PTP (gvfs's mtp and gphoto2); a udev rule in `/run/udev/rules.d`, read between systemd's `70-uaccess.rules` and `73-seat-late.rules`, takes the tag `uaccess` from the USB devices with `ID_PTP_MTP`, `ID_GPHOTO2`, `ID_MEDIA_PLAYER` or `ID_MTP_DEVICE`, removes the ACL and gives the node to the group `wheel`; for devices that are plugged in, the programs of `schule` that have the device node open are ended (for Files gvfs's process for that device; an open file would otherwise outlive the rule, also through the kernel's USB authorization, which was tried first); webcams, microphones, headsets, keyboards and mice are not touched. Both behave like the other blocks: sent through the same authenticated channel to the root service, files below `/run` only (a restart lifts them; lifting a block gives devices that are plugged in their access back), applied again by the app to a device that comes back while the room's switch is on, shown to the pupil (see the next point). No setting in Device setup, nothing in `config/`.
- **The switch *LocalSend* (added on 21 Dec 2026, maintainer's decision; first coupled to the network drive block, a switch of its own since the same day):** the internet block keeps local networks reachable, so LocalSend still carried files between the pupils' devices and from phones in the same Wi-Fi with every block on. Network drives and LocalSend are two different things (the pupils' own drive versus exchanging with others), so *LocalSend gesperrt* (English *LocalSend blocked*) is a sixth switch beside *Netzlaufwerke gesperrt*, which stays as it was: in the pane (*Sperren*: *Bildschirme*, *Internet*, *Netzlaufwerke*, *LocalSend*, *USB-Sticks*, *Mediengeräte*), in the menu *Geräte*, in the tile's and the large view's menu, with its own count, mark and icon, applied again on its own to a device that comes back. On a pupil device: two firewalld policies, `goldfish-classroom-nolocalsend-in` (ANY to HOST) and `-out` (HOST to ANY), priority -200 (before the zones' rules, where the service `goldfish-localsend` opens the port, and before the internet block, which accepts local networks), reject TCP and UDP to port 53317, LocalSend's port for its multicast announcements (group 224.0.0.167), its HTTP API and its transfers ([LocalSend protocol](https://github.com/localsend/protocol)); shipped disabled and enabled in the runtime configuration only, like the internet block (put back after a reload or a new start of firewalld while the block is meant to be on, lifted by a restart), and open connections to or from that port are ended. A running LocalSend of `schule` is ended (`flatpak kill`, as `schule`); started again, it gets nothing through until the block is switched off. Property `LocalSendBlocked`, state key and command `localsend`; the device reports the block as on only while both policies are on, and if only one could be enabled, it is disabled again. *Meine Dateien*, which restarts a running LocalSend when someone signs in or out (the alias), does not start it again while LocalSend is blocked. The pupil sees its own white icon (a struck-through send arrow) and the row *LocalSend gesperrt* in Quick Settings. Teacher PCs are not affected (no pupil side runs there). Works without a school server.
- **The blocks in the system indicators (added on 19 Dec 2026, maintainer's decision):** the pupil sees every block that is on (Internet, Netzlaufwerke, LocalSend, USB-Sticks, Mediengeräte) as one white symbolic icon among GNOME's system indicators at the right of the taskbar (network, volume, power), with GNOME Shell's Quick Settings API for extensions (a `SystemIndicator` added with `addExternalIndicator`), without text, with or without a connected app; the Quick Settings menu that opens on a click has at its top one row per block that is on, with the same icon and its name (*Internet gesperrt*, *Netzlaufwerke gesperrt*, *LocalSend gesperrt*, *USB-Sticks gesperrt*, *Mediengeräte gesperrt*). Nothing there lifts a block. The indicator *Fernansicht aktiv* (with *Melden*) carries no marks or entries of the blocks any more.
- **Showing the teacher's screen** (*Bildschirm zeigen*; added on 19 Dec 2026, maintainer's decision): the reverse of *Ansehen*. The app shows the screen of the device it runs on to all devices of the room (menu *Geräte*) or to one (the tile's menu and the large view's menu), in one of two modes chosen at the start: *Bildschirm zeigen* (full screen: the device shows only the teacher's screen and takes no input, like *Sperren*, and the pupil cannot leave it) or *Im Fenster zeigen* (a normal window *Lehrerrechner* that the pupil can move, resize, minimise or close; closing it ends the showing for that device). When the showing starts, in either mode and for all devices or one, the app's window minimises itself, and the sending side starts only after that, so the pupils never see the tiles of their classmates; on the teacher PC the Shell extension then shows *Bildschirm wird gezeigt* in the taskbar at the place and in the style of the pupil's *Fernsteuerung aktiv* (the orange pill), and its menu has one entry, *Zeigen beenden*, nothing that opens the app (it follows the app's actions exported on the session bus). While the screen is shown the app has no banner of its own (the taskbar says it): the menus offer *Zeigen beenden* instead of the two start entries, and a tile whose device shows it has a mark. View only, the picture only: nothing a pupil does reaches the teacher PC, and no sound is carried. Technique: the one of the large view, not a video stream. `goldfish-classroom-capture --show`, started by the app in its own session, records the screen with Mutter's ScreenCast interface (primary monitor, with the pointer, at most 5 frames a second) and is the RFB 3.8 server for all devices at once; `goldfish-classroom-viewer`, started on each device by the root service as `schule`, is the client and sends no input. Only changed 64x64 tiles are sent, text and flat areas lossless (Tight with zlib), photos as JPEG of quality 80; a still screen sends nothing. Every update is encoded once and the same bytes go to every device (Tight's zlib streams are reset in every rectangle, so an update does not depend on what a device got before); a device that is behind gets the tiles it missed from the newest picture. The rate is limited for all together: at most 4 updates a second, and after an update the next one waits until each device has had no more than 2 Mbit/s on average. Transport and permission: the root helper opens one more SSH connection to each device with the school key (command `view show`) and connects it to a socket of the sending side in the teacher's runtime directory that only root is served on; the device hands the connection to its viewer as a file descriptor. So the pupil side opens no port, and nothing new authenticates or encrypts; `schule` on a pupil device can neither start a showing (the viewer shows nothing without that descriptor, the service accepts `view show` only from the SSH sessions' system user and only while a controlling device says that it shows) nor reach a teacher PC's screen (it is offered on no network port). In full screen the Shell extension puts its cover over every monitor as for the lock, black, with the viewer's picture on the primary monitor; if the viewer ends, the cover stays and the teacher PC connects a new one. Showing in full screen comes before the lock's cover: a locked device shows the teacher's screen and is locked again when the showing ends; a device locked while it shows in a window shows the lock. A device that joins the room or comes back while the screen is shown to all gets it too. While the screen is shown, the app and each viewer hold an idle inhibitor, so neither the teacher PC's screen nor a device's goes dark because nobody touches it. The showing ends with *Zeigen beenden*, when the app's window is closed, when the root helper ends (the permission is gone) and with a restart of either side; it lives in memory only. Showing and the four blocks are independent: a device keeps its blocks (internet, network drives, USB sticks, media devices) while it shows the teacher's screen, in full screen or in a window, and starting or ending a showing switches none of them on or off; the showing itself reaches the device through the SSH connection on the local network, which the internet block accepts. Not built: sound, showing a single window or another monitor, pupils showing their screen to the room.
- **The pane *Alle Geräte* (changed on 19 Dec 2026, maintainer's decision):** the app shows at the right of the tiles a utility pane in the sense of the GNOME HIG (libadwaita's `AdwOverlaySplitView`, sidebar at the end, with its own header bar *Alle Geräte*), so that the teacher sees at all times what is switched on for the room. Groups, without explanatory sentences: *Sperren* with the switches *Bildschirme* (first: the strongest measure; it replaces the header buttons *Alle sperren* and *Alle entsperren*, which are gone), *Internet*, *Netzlaufwerke*, *LocalSend*, *USB-Sticks*, *Mediengeräte*; *Zeigen* with *Zeigen als* (*Vollbild* or *Fenster*, kept for the session) and the button *Bildschirm zeigen*, while the screen is shown only *Zeigen beenden*; *Meldungen* with *Alle Meldungen entfernen* (insensitive while no sign is raised); *Gerätesteuerung* with *Alle Geräte einschalten*, *Alle Geräte neu starten* and *Alle Geräte ausschalten* (asking first as before). A switch always sets every device of the room: on, also the devices that come (back) later, as the room's switches did before; off, also the devices that were set one by one in their tile's menu. While devices differ from a switch, its row shows beside it how many have the block or lock in force: "3 von 8" counts the connected devices of the room that last reported it, of all connected devices of the room (devices that are off or unreachable are not counted); no count while all agree with the switch. A toggle button in the header shows and hides the pane. While it is hidden, or the window is too narrow for the tiles beside it (an `AdwBreakpoint`), the header has the menu button *Geräte* again, an ordinary menu with the same entries (*Bildschirme gesperrt*, *Internet gesperrt*, *Netzlaufwerke gesperrt*, *LocalSend gesperrt*, *USB-Sticks gesperrt*, *Mediengeräte gesperrt*, then *Bildschirm zeigen* and *Im Fenster zeigen* or *Zeigen beenden*, *Alle Meldungen entfernen*, the three power entries); the pane never lies over the tiles. The pane scrolls in a low window; the tiles share the width that is left. The tile's menu and the large view are unchanged.

## Version 4 feature: School server

*Scope addition decided by the maintainer for version 4; optional, off unless a device is given one of its two roles (cache, school server). A school without either works exactly as before, and design rule 1 ("no server at the school") stays true for it. For this feature only, it lifts "a local image cache inside the school" out of "Not part of version 1"; version 1 itself does not change. The separate repository `wi-wissen/goldfish-pond` is not continued.*

There are two independent roles. A **cache** (*Updates zwischenspeichern*) keeps the system image and the apps for the other devices; a school may have several, typically one per room, and may have caches without a school server. The **school server** (*Schulserver*) is the one central device: it keeps an inventory of the devices, hands out the school's settings and the list of caches, holds accounts and folders for pupils and teachers, gives teachers the classroom permission when they sign in, and can wake, restart and switch off devices. The school server may also be a cache. Every device keeps working on its own when these devices are off.

- **Built in this repository:** in Python like the other tools, apps in GTK 4 and libadwaita. Self-contained in `server/` (server and device side), installed by `build/87-server.sh`, like `netdrives/` and `classroom/`.
- **Large third-party parts are not baked into the image.** Samba (the official image `quay.io/samba.org/samba-server`, configured through a sambacc JSON file), zot and nginx run as Podman containers started by systemd (quadlet units shipped in the image). A container image is pulled when its function is switched on, never before. Their versions are pinned by digest in `server/containers.lock`, so the VM test runs exactly what schools get; a change of a pin is one commit, made after the VM test has passed. All files and all state lie in normal folders on the server's disk under `/var` and are passed into the containers: state in `/var/lib/goldfish-server/`, the shared folders in `/var/srv/goldfish/`, the caches in `/var/cache/goldfish-server/`.

### Roles and pairing

- **Roles:** two independent keys in `device.json`, `"cache": true` and `"server": true`, or two independent switches on the new page *Server* of *Device setup*: first *Updates zwischenspeichern* (with the cache's disk usage), then *Schulserver*. The cache role is set only by its switch (or by `"cache": true` in a stick's `device.json`, like the other keys of that file). The school server role can also come from the name in `server.json` (below); a switch set in *Device setup* is kept as an explicit `true` or `false` in `device.json` and wins for that device. Roles and overrides are per device and never distributed; a teacher PC may take either role. With the school server role the page also holds: distribute settings on or off, server change, backup and restore.
- **Service:** one root service, `goldfish-server.service`, on a device with at least one role. It answers the devices over HTTPS on port 47110, opened by the firewall for private networks only, and announces itself with mDNS (`_goldfish-server._tcp`, TXT: which roles, room). With only the cache role it answers pairing and status only. When the first role is switched on, it creates a self-signed certificate (Ed25519 or ECDSA P-256, kept in `/var/lib/goldfish-server/tls/`, root only); the SHA-256 fingerprint of that certificate is the device's identity, and each cache has its own. Switching a role off stops its parts and keeps the data.
- **Why a proof is needed at all:** the school server hands out the Wi-Fi password and the admin password's hashes, and a device takes its settings and its system image from these devices; so a device must know it talks to the right one, and the server must know the device belongs to the school. There is no approval step and no waiting list on the server, in either way of pairing below.
- **`server.json`** of the configuration package (stick, and the page *USB stick* on an installed device, like the other topic files): `"version": 1`; `"key"`, a random school pairing key (32 random bytes, base64; made by the configuration editor in the browser like the classroom key, or by `openssl rand -base64 32`), plain on the stick like the admin password and stored on a device readable by root only (encrypted with its TPM 2.0 where it has one, see "Secrets on the disk"); `"server"`, the device name of the school server (for example `r12-01`), optional. Nothing else. It holds no address and no fingerprint, because the stick is written before the server exists. The configuration editor labels the name *Schulserver: Gerätename*. If it is left empty, nothing is asked at installation: the school server is the device on which the switch *Schulserver* is turned on in *Device setup*, and the other devices find it by the key proof. There is one school server per key; a device that ever sees two pairs with neither, and *Device setup* says so.
- **Role from the stick:** a device whose name equals `server` takes the school server role by itself at its first start and after *Apply* on the page *USB stick*. An explicit switch in `device.json` wins.
- **Pairing with the key** (nothing to type or confirm anywhere): a device with `server.json` finds the school server through mDNS (TXT of `_goldfish-server._tcp`: device name, roles, room): by its device name, or, if no `server` is named, as the one device announcing the school server role. It also pairs the same way with every cache it finds; a cache is used only after it proved the key. Both sides prove to each other that they hold the school pairing key without sending it, bound to the server's certificate: TLS with a pre-shared key if the image's Python and OpenSSL support it cleanly together with the certificate, otherwise an HMAC challenge and response in both directions over the TLS connection that includes the certificate fingerprint (*to verify in the stage:* which of the two). After the proof the device pins the certificate fingerprint and gets its own token; the key is not needed again for that server. If the server is not there yet (a class set installed before the server), the device retries at every boot and every update check until it finds it.
- **Why this is safe enough:** whoever has the stick already has the admin password; the key never travels over the network; a false server without the key cannot complete the proof, so it gets nothing and no device follows it.
- **Pairing in *Device setup*** (one device added later, without `server.json`): *Mit Server verbinden*, choose the server or cache found by mDNS or type its address, type its admin password; nothing has to be done at the server. The confirm dialog shows a security notice, *Ist das der richtige Server?*, with a short code and where to find the same code on the page *Server* of that device; the person may compare it or simply continue. It protects against one thing: the admin password typed at the device is sent to the device found in the network, and a false server would receive it. The code is four groups of four characters (base32 of the first 80 bits of the certificate fingerprint): a false server would have to find a certificate with the same 80 bits, which is out of reach, while fewer characters would make that feasible. The server checks the password and gives the device its own token.
- **After pairing:** the token is stored on the device readable by root only (`/var/lib/goldfish/server/`; encrypted with its TPM 2.0 where it has one, see "Secrets on the disk"). From then on the device talks only to a device with exactly the pinned fingerprint. Certificate checks are never switched off; pinning the fingerprint is the check.
- **Caches in a school with a school server:** a cache device is paired with the school server like any device and reports that it is a cache. The school server hands every paired device the list of caches (address, certificate fingerprint, room); this list applies in addition to the caches a device proved by the key.
- **Inventory:** every device paired with the school server reports at boot and at every update check: device name, room and seat, MAC addresses (wired, wireless), IP addresses, vendor, model and serial number, CPU, RAM, disk size, image version. The server adds the time last seen. The app *Schulserver* lists them on its page *Geräte*, filterable by room, name and version, with its roles and CSV export (same column order as `inventory.csv` of the stick, then the further columns).

### Settings distribution and server change

- **Distributed:** with *distribute settings* on, the server hands out its own configuration files unchanged: `network.json`, `apps.json`, `desktop.json` with its wallpaper, `rooms.json`, `netdrives.json`, and the admin password (below). Each answer carries an ETag. Devices fetch at boot and at every update check and apply a changed file with `goldfish-apply-setup --package`, exactly as the page *USB stick* does: a topic without a file on the server stays as it is. The server's settings are changed in *Device setup* on the server or on its page *USB stick*; there is no other editor.
- **Never distributed** (per device): `device.json` as a whole, that is the device name (room and number), the teacher role, *Beim Start* (`login`) and the two roles; `server.json` (it comes only from the stick) and the device's token; the SSH host key and its certificate; the server's own TLS key.
- **School-wide secrets**, each decided: only what the stick already carries today, and only over the pinned HTTPS channel to paired devices.

| Secret | Distributed | How |
| --- | --- | --- |
| Admin password (`admin.json`) | yes | as the two hashes the server holds itself, the account's password hash and the boot menu's PBKDF2 hash; never the plain password |
| Wi-Fi password (`network.json`) | yes | read from the server's own Wi-Fi connection, applied like the stick's |
| School key (`classroom.json`) | yes | as the file itself, applied like the stick's; every device keeps the key, so the classroom management works without the server (*changed on 19 Dec 2026, maintainer's decision*; before: not from stage 5 on) |

- **Server change:** on the old server, *Device setup* → *Server* → *Server wechseln* takes the new server's address and fingerprint and announces them. A device switches only after it has reached the new server and verified that fingerprint; otherwise it stays with the old one. Accounts, groups, settings, the device list with the devices' tokens and optionally the files move by **backup** on the old server and **restore** on the new one (one archive, made and read on the page *Server*), before the change is announced. A device that was off for the whole change is paired again by hand.

### Cache for the system image and the apps

- **Switched on** with *Updates zwischenspeichern* on the page *Server*; it pulls zot and nginx. nginx serves the cache over HTTPS on port 47111 (private networks only) with a certificate of its own for that port: self-signed, not a CA (`basicConstraints` `CA:FALSE`, `extendedKeyUsage` `serverAuth`), valid only for the cache's own names (`NAME.local`, `NAME`) and its current IP addresses, made again with the same key when they change; its private key stays root's on the cache. A device gets this certificate only over the pinned connection to the cache's port 47110 (so the identity fingerprint vouches for it).
- **Caches must be trusted for the system image:** the image is fetched by tag and is not signed, so a false cache could hand out a wrong system (the apps are protected by Flathub's and FlatPark's signatures anyway). Therefore a device uses only caches whose fingerprint it knows: from the school server's list, or caches that passed the key proof of `server.json` and were pinned, or the one cache it was paired with in *Device setup*.
- **Trust on the device:** the device puts exactly each known cache's port-47111 certificate into the system trust anchors (a p11-kit object `/etc/pki/ca-trust/source/goldfish-cache-*.p11-kit` with the category *authority*: Fedora's `update-ca-trust` leaves a certificate that is no CA out of the TLS bundle when it lies in `anchors/` as plain PEM; the certificate itself stays `CA:FALSE`, so OpenSSL refuses it as the issuer of any other certificate) and into `/etc/containers/certs.d/HOST:47111/`. As the certificate is no CA, it vouches for nothing but that cache's own names. The device removes both again as soon as it no longer uses the cache: the school server no longer lists it, it answers that its role is off, or another certificate answers in its place. A cache that is only switched off keeps its entry and is skipped while it does not answer.
- **Order:** a device uses the cache of its own room first, then any other cache of the list, then the internet. In a school without a school server a device uses its pinned caches in the same order, then the internet.
- **System image:** zot as a pull-through cache of the registry (sync extension with `onDemand`). A device gets a `registries.conf.d` file naming its caches as mirrors of the image's registry in that order, and each cache's certificate in `/etc/containers/certs.d/`; bootc tries the mirrors in order and falls back to the registry when none answers. The file is rewritten when the list changes.
- **Apps:** nginx `proxy_cache` in front of Flathub (`https://dl.flathub.org/repo/`) and, as a second entry, FlatPark (`https://dl.flatpark.org/`). Summary files (`summary`, `summary.sig`, `summary.idx`, `summary.idx.sig`) are not cached or only for minutes; objects and deltas are cached long. nginx follows upstream redirects itself and never passes them on to the device. GPG verification is unchanged.
- **Switching:** before each app installation and update, `goldfish-apps` takes the first cache in that order that answers and sets the remote URL of `flathub` and `flatpark` to it, or back to the origin when none answers (`flatpak remote-modify --url`); the cache's certificate is trusted through the system trust anchors above. Only the app sources and the image point to a cache, never general traffic: browsers and other programs go to the internet directly as before.
- **Extra data through the cache:** an app whose files are Flatpak *extra-data* downloads them from the absolute URL in its signed metadata, not through a remote's URL; FlatPark's *Concat* is such an app (its program, a `.deb` from `github.com/jub0t/Concat/releases`, and its fonts from `github.com/flatpark/prebuilt/releases`). So the cache offers extra data too: before installing or updating an app from a remote that points to a cache, `goldfish-apps` reads the app's extra data from the remote's metadata (`[Extra Data]` of `flatpak remote-info --show-metadata`), fetches each file from that cache (by SHA-256 and name; the cache fetches it once from the publisher's URL, keeps it only if size and SHA-256 match, within its storage limit) into Flatpak's local lookaside (`$FLATPAK_USER_DIR/extra-data/SHA256/NAME` of the pulling process, root for the system installation), lets Flatpak install and removes the files. Flatpak checks size and SHA-256 against the signed commit, so the cache needs no trust for this. Without a cache, or when the cache cannot give a file or Flatpak rejects it, Flatpak downloads it from the publisher as before (no error for the user). The hosts of the extra data (`github.com`, `release-assets.githubusercontent.com` for Concat) must then be let through by a school's web filter for the cache device (or for every device without a cache).
- **Answered in stage S3** (the VM test log repeats them): flatpak reads the summary again at once after the URL switch (the next request is `summary.idx` at the new URL); the image has no Flatpak front end (GNOME Software is removed), and `goldfish-apps` switches the remotes under its own lock; FlatPark (`dl.flatpark.org`, Cloudflare) is an OSTree repository with a summary index like Flathub, no redirects were seen, its large files are extra-data on GitHub (above); no HTTP 421 occurs when nginx sends the origin's name by SNI and as `Host` (`proxy_ssl_server_name on`); ostree's `tls-ca-path` is **not** enough: flatpak fetches `summary.idx` and the sub-summaries with its own HTTP code, which trusts only the system trust store (tested: error 60 with `tls-ca-path` alone), hence the system trust anchor with a certificate that is no CA.

### Accounts, groups and folders

- **Accounts** live on the server only: username, display name, role (*Schüler:in*, *Lehrer:in*, *Admin*), groups. Sources: by hand, CSV import and export, import from beste.schule. Every import shows the same preview (new, changed, no longer in the source) before anything is applied. Signing in is always checked by the server itself and works without internet.
- **Usernames** are built by the server from a pattern, a setting of the server; the default is `{vorname}.{nachname}` (placeholders `{vorname}`, `{nachname}`, and `{v}` for the first letter of the first name). Each name part is made lower case; `ä`, `ö`, `ü` become `ae`, `oe`, `ue` and `ß` becomes `ss`; other accents are stripped (Unicode NFKD, combining marks removed); every other character that is not `a`–`z` or `0`–`9`, spaces included, becomes a hyphen; runs of hyphens become one, and hyphens at the start or end are removed. On a collision the lowest free number from 2 on is appended (`anna.schmidt2`).
- **Identity is never the username.** Every account has an internal id; an account from beste.schule also keeps the id beste.schule delivers. An import matches by that id (CSV: by an optional `id` column, otherwise by username). A username, an appended number included, is never rebuilt: it stays the same across later imports, and a renamed person keeps account, username and files (only the display name changes).
- **Groups:** a group's identity is its internal id; a group from beste.schule also keeps the id beste.schule delivers, and an import from there matches groups by that id, never by name (a group renamed there is renamed here and keeps its folder's content). Only a group that has no such id yet (made by hand or by a CSV file) is taken by its exact name, and the import then gives it the id. A group's name is shown as the source writes it; upper and lower case matter (`Chor` and `chor` are two groups) and names need not be unique. A group's **folder name** (on the disk, and the name of the drive on a device) is unique ignoring case: normally the group's name (characters a folder or a Windows share cannot have, such as `/`, become a hyphen); a folder that exists keeps its name, and a group that arrives later and would differ from it only in case gets an underscore appended (`Chor_`, a third one `Chor__`); of two groups arriving in one import the one written all in lower case keeps the plain name (`chor` and `Chor_`), otherwise the one with the lower id. The app shows the folder name next to a group where it differs from the name. The Samba share behind it has its own technical name (lower case, ASCII), also unique.
- **First passwords** are exactly one German noun, for example `Apfel`, from a word list shipped in the repository whose licence is compatible with GPL-3.0-or-later and stated next to it (*to verify in the stage:* the choice of list). They are made to be said aloud: the admin clicks *Passwort neu setzen*, says the word, the pupil types it at their seat. The app gives out the first passwords as a printable list and as a CSV export, for one group or for the whole school; one line per account that has a first password, with the columns group (the class, otherwise the first group), display name, username and first password, so that a list for the whole school can be sorted and handed out per class. A first password **must** be changed: it is valid only for the first sign-in in the sign-in window of *Meine Dateien* on the device, which then asks for a new password at once, as part of the sign-in; Samba gets the account only once the person has set their own password. The same holds after *Passwort neu setzen* by the admin, which also removes the account from Samba until then. A first password set by *Passwort neu setzen* expires at midnight if it is not used; the first passwords of newly created or imported accounts stay valid until their first use. After 5 wrong attempts an account is blocked for 5 minutes (on the server). *Changed on 19 Dec 2026, maintainer's decision:* the attempts count per account and device, so the block holds only on the device where they were made; a successful sign-in there clears the count, and a password reset by a Lehrer:in or the Admin lifts the block on all devices at once.
- **Accepted compromise:** a first password is knowingly weak. It only has to stop classmates from simply taking an account that has not been used yet; it does not stop a determined attack.
- **Password dialog** (the forced first change and *Passwort ändern*): only the fields and the rule *Mindestens 8 Zeichen*; no other text, no explanations.
- **Password change:** *Passwort ändern* in the indicator's menu next to the clock (shown while signed in to the school server, with the drives, *Dateien öffnen* and *Abmelden*); the sign-in window stays as it is (*Anmelden*, *Ohne Anmeldung weiter*). The change goes to the server over the pinned channel, and the server writes it to Samba. The service keeps no plain passwords: a password hash for its own check, and for Samba the NT hash (sambacc `nt_hash`) if sambacc accepts it in the stage, otherwise the password in Samba's configuration file, root only.
- **Samba in the container:** users and groups come only from the configuration file `goldfish-server` writes; the service is the single source and can rebuild it at any time. A deleted account is removed from Samba at once. sambacc's permissions method is `none`, so the container does not walk or change the folders at start. Files belong to numeric IDs the service assigns (one range, never reused while a deleted account's files are kept). Port 445 is opened for private networks only. *Technical note (19 Dec 2026, maintainer's decision):* port 445 is open only on the device where the role *Schulserver* is on (runtime rules of firewalld, added when the role starts, removed when it stops); accounts with the role Admin write in group and school folders like Lehrer:innen; accounts missing from an import's source are kept (default), locked (no sign-in, files stay, unlocked when they are back in the source or by the switch *Gesperrt*) or deleted.
- **Folders:** one per account, one per group, one for the school, as real folders in `/var/srv/goldfish/`. Write permission per folder: *alle* or *nur Lehrer:innen*. *Mit Ordnern abgleichen* fixes owners and permissions after files were copied in directly.
- **No hard quotas.** The page *Ordner* shows how much space the server has left and who uses how much, per account folder and per group folder, sorted; the numbers come from a periodic scan of the real folders (and after *Mit Ordnern abgleichen*). The admin tidies up, or talks to the person.
- **Full disk:** when free space on the file system of `/var/srv/goldfish` falls below a fixed amount (5 GiB), the service makes all shares read-only and the app says so prominently on every page; above it again, they become writable. So the system itself never runs out of space. *To verify in the stage:* the exact Samba mechanism (read-only shares in the sambacc configuration and a reload, without dropping open connections).
- **Accepted compromise:** one person can fill the storage; the overview shows who it was.
- **Deleted group:** its folder leaves the shares at once and gives up its folder name (it is moved to `/var/srv/goldfish/geloescht/`); it is kept 30 days, then removed, like a deleted account's files.
- **Deleted account:** signing in ends at once; the files are kept 30 days, then removed. The school admin may open pupils' folders from the app; each opening is logged. The app never offers teachers' folders. Whoever has the server's admin password can technically read the disk; the documentation says so.
- **On the device:** a paired device shows the server as a service *Schulserver* in the sign-in window of *Meine Dateien*, without a `netdrives.json` entry. After the sign-in the device asks the server for the person's drives (own folder, groups, school) and mounts them as `smb://` drives, as with a Windows server. SMB itself is not pinned, as with any SMB server.
- **Accepted compromise:** all devices use the shared account `schule`, so LibreOffice may show another person's lock as one's own. Not solved. Windows clients are not supported.

### Appearance of a signed-in person

*Decided by the maintainer on 20 Dec 2026; the store changed on 21 Dec 2026.* A person signed in through *Meine Dateien* whose own drive is mounted sets exactly five things, and nothing else of a session is ever kept: this is deliberately no roaming profile.

- **The five:** *Stil* (light or dark, GNOME's `color-scheme`), *Akzentfarbe* (GNOME's nine accent colours), *Hintergrund* (the school's wallpaper or one picture of the selection in `config/wallpapers/`, named in `config/WALLPAPER-CREDITS.md`; no own pictures) and *Zeiger* (mouse and touchpad speed, from -1 to 1, defaults as `MOUSE_SPEED` and `TOUCHPAD_SPEED` of `school.env` and the device's `desktop.json`) and *Anordnung* (Taskleiste or Dock; without a choice the device's layout; added by the maintainer on 21 Dec 2026).
- **Window:** *Darstellung* in the indicator's menu, between *Dateien öffnen* and *Passwort ändern*, shown only while the person's own drive is mounted; a small libadwaita window with the groups *Stil* (two preview cards), *Anordnung* (two preview cards), *Akzentfarbe* (round swatches), *Hintergrund* (thumbnails, the chosen one with an accent ring and a check) and *Zeiger* (two sliders with a mark at the default). No explanatory text. Without a personal drive there is no such item.
- **One store for everyone** (*decided by the maintainer on 21 Dec 2026*, replacing the storage with the account on the server): the file `.goldfish.json` in the root of the person's own drive. With the Goldfish school server that is the own folder (*Eigene*, marked by the server); with other servers it is the drive marked `"personal": true` in `netdrives.json` (at most one; editable on the stick, in both configuration editors and on the page *Network drives* of *Device setup*). *Meine Dateien* reads and writes it through the mounted drive as `schule`, never as root; a write replaces the whole file (atomically where the protocol allows). The file is the person's, so it is hostile input: at most 4 KiB of strict JSON (one object, no duplicate keys), only the five known keys, each value checked on its own by the one validator of the image (`goldfish_appearance.py`: style and accent from their lists, the wallpaper only as an id of the selection, never a path or address; speeds limited to -1 to 1, the layout one of the two); a link or anything but a plain file is not read or written; whatever is not valid is ignored and the device's default holds for it. A drive that cannot be written (the school server's shares read-only below the free-space limit, a read-only share) keeps a change only for the session; nothing else breaks. The file is part of the normal file backup. The server keeps no appearance: no endpoint, no value with the account.
- **Applied** at every sign-in on any device and at once when changed; *Abmelden* and a restart bring back the device's defaults. The layout is switched in the running session: the screen is covered by a still picture of itself, the old layout's extensions are turned off, then the new one's on, and the picture fades out; GNOME Shell is not restarted. While signed in, the five are the account's wherever they change: in the window, or in GNOME Settings for style, accent colour and the speeds (the session's own dconf settings, which the reset at boot deletes). The wallpaper stays locked for `schule`: a small root helper (`goldfish-account-db`, a socket for `schule`, which takes only an id of the selection or one of the two layouts) applies it, and the layout, as a dconf system database in `/run`, read after the locking database, so `schule` itself still cannot change it. GNOME's and Fedora's wallpapers are not in the image, so Settings offers none.

- **The device's default** (*decided by the maintainer on 21 Dec 2026*): `desktop.json` `"appearance"` sets style, accent colour and a wallpaper of the selection for the shared account (`{"style", "accent", "wallpaper"}`, the same values; missing keys keep the system's defaults; a `"wallpaper"` picture of the device's own wins over the selection). It comes from the stick, from *Device setup* or from the school server like the rest of `desktop.json`, applies from the next start, and is what a person's own *Darstellung* overrides and what *Abmelden* brings back. The selection of `config/wallpapers/` is in every image (with its credits in `/usr/share/backgrounds/goldfish/CREDITS.md`), with or without the school server.
- **Device setup's page *Desktop*** shows the same pickers as the window *Darstellung* (*Anordnung*, *Stil*, *Akzentfarbe*, *Hintergrund*: the default, the device's own picture and the selection, *Zeiger*); the bookmarks have their own page *Lesezeichen*. *Apply* (*Übernehmen*) sits at the end of the page's header bar.

### Teacher permission and power

- **Everything works without the server** (*changed on 19 Dec 2026, maintainer's decision*; before, the school key was to live on the server only): the school key of `classroom.json` stays on every device exactly as in version 3 (root only; `schule` never reads it; the school server hands it out with its settings like the other files). The admin password opens *Klassenraum* on every device through the standard polkit dialog, checked on the device, every time, with nothing remembered; fixed teacher PCs (`"role": "teacher"`) work with the device's key. None of this depends on the server: paired or not, reachable or not. The app has no password prompt of its own, and the server checks no admin password for the classroom.
- **Teacher permission** (the one thing the server adds): signing in on a device as *Lehrer:in* gives the classroom permission until sign-out, at the latest midnight. A root helper on the device creates a throw-away Ed25519 key pair (root only; `schule` never reads it); the server signs an OpenSSH user certificate for it with the school key of its own `classroom.json` (principal `goldfish-classroom`, valid until midnight), for the session of a Lehrer:in only. While the certificate is valid, the device acts as a teacher PC for the app *Klassenraum* (the same polkit rule, written to `/run`), and the app's root helper connects with the throw-away key and its certificate instead of the school key, so the permission also ends on the pupil side when the certificate expires. Sign-out, midnight and a restart delete the key and the rule, and the app's root helper ends its connections. The certificate itself stays valid until midnight; this is accepted, as only the deleted key could use it. What decides on a device is polkit; the certificate is a second limit, not a protection against root on the device, which holds the school key anyway.
- **Pupil side:** `goldfish-classroom-prepare` writes, next to today's line, a second line to the classroom `authorized_keys`: `cert-authority,restrict,principals="goldfish-classroom"` and the school's public key; sshd's `PubkeyAcceptedAlgorithms` adds `ssh-ed25519-cert-v01@openssh.com`. The forced command, `restrict` and every other setting stay. Host certificates are made on each device with the school key, as in version 3; the server signs none.
- **Without a school server** nothing changes: fixed teacher PCs, or the admin password; a device without `classroom.json` has no classroom management, with or without a server. The same holds for a school with only a Windows server or Nextcloud.
- **Power:** the app's page *Geräte* offers *Einschalten* (Wake-on-LAN with the MAC addresses of the inventory), *Neu starten*, *Ausschalten* and *Update jetzt laden*, for one device or a selection, only to devices in the server's own network. Commands go through the existing classroom channel (SSH on port 47100) with its commands; restart and switch off from the server show a notice on the device for 60 seconds first, *Update jetzt laden* starts what *Check for updates now* starts. This needs `classroom.json` on the server. A teacher PC paired with a school server is restarted, switched off and updated the same way, with the same notice, but power only: its sshd accepts only certificates of the school key for the principal `goldfish-power`, which the server makes for its own connection, and they reach a small root service that carries out exactly these three commands; nothing of the pupil side runs there, and the school key itself and a classroom certificate of a Lehrer:in (principal `goldfish-classroom`) are refused. For its own outgoing connections the teacher PC uses the school key as in version 3. No schedules.

### Import from beste.schule

- The admin signs in once at beste.schule in the browser; the app receives the answer on a loopback redirect (OAuth 2.0 with PKCE, public client), fetches groups, teachers and pupils, shows the preview and imports. The group marked as meta or main class becomes the class; the others become sub-groups; all are created.
- **Groups and the school year** (as the API behaves, recorded in stage S6 and confirmed by the maintainer): every group of beste.schule belongs to exactly one school year (`year_id`), and `/groups` delivers only the groups of the current year (`/me` names it with its first and last day). So within a school year a group keeps its id, and in a new school year all groups are new groups with new ids: last year's `5a` is no longer in the source, and there is a new `5a`. Nothing is carried over the year change. The preview lists every group that has an id of beste.schule which the source no longer has, with the size of its folder, each with the choice *löschen* (proposed) or *behalten* and one control that sets all of them; a group without such an id (made by hand or by a CSV file) is never in that list and never proposed for deletion. A deleted group follows the rule for deleted groups above and frees its name; an old group that is kept although a new group has its name is renamed `<name> alt` (the word in the app's language: `old` in English; a number from 2 on if that name is taken) and its folder with it, so that the current groups always have the plain names; a kept group whose name no new group has keeps its name. The preview shows these renames before anything is applied; when applying, old groups are deleted or renamed first, then the new ones are created.
- The maintainer provides a test account with dummy data, so the stage is verified against the real service; the VM test uses a small stand-in server that answers like it.
- *To verify in the stage:* that beste.schule allows a loopback redirect for a public client, and which API calls deliver the data.

### The app *Schulserver*

Same style as *Device setup* (sidebar), in two modes. The rights are enforced by the server, not by the app: every request carries either the admin's polkit-authorised local call on the school server or the signed-in person's session from *Meine Dateien*; the server checks the role and refuses everything else.

- **Admin mode:** on the school server, unlocked with the admin password through polkit as today. Pages: *Geräte* (inventory, CSV export, power), *Konten*, *Gruppen*, *Ordner*, *Import* (CSV and beste.schule). In the menu on the school server.
- **Teacher mode:** on any paired device, while a person with the role *Lehrer:in* is signed in through *Meine Dateien*, without the admin password; offered in the menu only then. It shows only the accounts with the role *Schüler:in* (name, username, groups) and one action, *Passwort neu setzen*, which shows the new first password (one noun, valid for one sign-in, until midnight). Nothing else: no other pages, no accounts of teachers or admins, no files, no groups, no deleting. Every reset is logged with who did it for whom.

### Not part of this feature

Any central or internet installation, a web interface, hard storage quotas, accounts across schools of one Träger, remote desktop set-up for the Träger, cloud storage, sign-in connectors for Active Directory, Nextcloud or LernSax, schedules, Windows clients, caching of files on devices.

### Stages of the school server

Each stage ends with its check, which runs completely in virtual machines on GitHub: the job `server` of `test-vm` (`.github/test-vm/server-test.sh`) installs the image twice and starts a server VM and a device VM (more VMs where a stage says so) on one virtual network (a bridge on the runner with DHCP and NAT to the internet, which the test can cut per VM). Hardware is only the additional test.

| Stage | Delivers | Done when |
| --- | --- | --- |
| S1. Roles, pairing, inventory | `goldfish-server.service`, certificate, mDNS; page *Server* in *Device setup* with both switches; *Mit Server verbinden*; `server.json` with pairing by the key and roles from the stick, its page in the configuration docs and its editor with the key generator; reports; app *Schulserver* with *Geräte* and CSV export | A device VM that gets `server.json` (at its first boot, and once by reading the stick) pairs by itself with the server VM named in it, also when the server VM starts later than the device; a server VM with the right name but without the key is refused and gets no report; a device VM whose name equals `server` takes the role by itself; with `server` left empty, a device finds the VM where *Schulserver* was switched on, and with two such VMs it pairs with neither and *Device setup* says so; pairing in *Device setup* with the admin password and the code still works, and a wrong admin password pairs nothing; the device appears in *Geräte* with name, room, seat, MAC, model, image version and last seen; the CSV export has the same values; screenshots of both pages and of the editor |
| S2. Settings distribution, server change | ETag answers, apply with `goldfish-apply-setup --package`, the secrets table, *Server wechseln*; the first form of the archive (settings and device list), completed in S7 | A bookmark and a Wi-Fi name changed on the server reach the device at its next check, a second check transfers nothing (ETag); device name, room, role and `login` of the device stay; the admin password set on the server works on the device (account and boot menu) and no plain password is in any file or log; a change announced for an unreachable or wrong-fingerprint server leaves the device with the old one; a change to a second server VM that restored the old one's archive moves it |
| S3. Caches for image and apps | cache role, zot and nginx quadlets with pinned digests, the cache's own certificate for port 47111, the list of caches, trust anchors, `registries.conf.d` mirrors in order, cache choice in `goldfish-apps` | With two caches in different rooms (four VMs: server, two caches, device), the device stages the registry's image and installs an app from Flathub through its own room's cache (hits in zot's and nginx's logs, no direct download while the device's internet is cut); Concat comes through the FlatPark entry, its extra-data included, while the device's internet is cut, and starts; the anchored certificate is refused for any other name; with its room's cache off it uses the other, with both off the origin; a cache whose role is switched off is dropped with its trust anchor; a cache with a fingerprint not in the list is never used; the caches are two VMs in different rooms with *Updates zwischenspeichern* switched on in *Device setup*; a device that announces itself as a cache without the key is never used; in a school without a school server a device paired with a cache by the key updates through it; the points marked "to verify" are answered in the test log |
| S4. Accounts, folders, Samba | *Konten*, *Gruppen*, *Ordner* with the space overview; sambacc configuration; read-only below the free-space limit; CSV import with preview and export; first passwords from the word list and their list; teacher mode of the app *Schulserver*; *Schulserver* service and the forced first change in the sign-in of *Meine Dateien*; *Passwort ändern* in its indicator menu | In the device VM a pupil and a teacher sign in through *Meine Dateien* with their first password, must set a new one (5 wrong attempts block the account for 5 minutes, a reset password expires at midnight), and then get their own, group and school folders; the first password does not work a second time and Samba knows no account before the change; the permission matrix (write per folder, no foreign own folder) holds; the overview names the account that wrote a large file; below the limit all shares are read-only and the app says so, above it they are writable again; a password changed through the indicator menu works and the old one does not; a deleted account cannot sign in at once; a CSV import shows the preview before it changes anything, and a second import with a changed last name keeps the username; the CSV export of the first passwords for the whole school has a group column and one line per account with a first password; a teacher signed in on the device VM opens the app in teacher mode, resets a pupil's password and that pupil signs in with the new first password; the same teacher session is refused for a teacher's account, for deleting and for every other API call; a pupil's session is refused entirely; the reset is in the log |
| S5. Teacher permission, power | teacher certificates signed by the server with the school key, throw-away key, `authorized_keys` line, power on *Geräte* | *Changed on 19 Dec 2026, maintainer's decision.* With the server VM switched off, the admin password opens *Klassenraum* on a device VM through the polkit dialog and locks a second device VM (three VMs in this stage), and a wrong password opens nothing; a teacher signed in on the device VM opens *Klassenraum* without the admin password and locks the second device VM; after sign-out polkit asks again, and with a certificate that expired the pupil side refuses; a pupil account gets no certificate; from *Geräte* the server wakes, restarts (notice shown for 60 seconds, screenshot) and switches off the device VM and starts its update check; a teacher PC VM locks the second VM with the school key and takes from the server only restart and switch-off (with the notice) and the update check |
| S6. Import from beste.schule | loopback sign-in with PKCE, import with preview and group rules | In the VM test, against the stand-in server: groups, teachers and pupils arrive with the meta group as class and the others as sub-groups, through the same preview as CSV; groups are matched by id (a renamed class stays the same group, `Chor` and `chor` are two groups with two folders, `Chor` and `chor_`, each reached by its members through Samba), and a new school year deletes an old group or keeps it as `5a alt`; the same import runs once against the real service with the maintainer's test account, recorded in the stage report |
| S7. Backup, restore, documentation | one archive with or without files; README section, website page `site/server/` (English and German), configuration docs for the `cache` and `server` keys of `device.json`, checklist in `docs/TESTING-HARDWARE.md` | A backup of the server VM restored on a fresh second server VM serves the same accounts, groups, settings and files, and the paired device reaches it after the announced change; `build/check-config-docs.py` passes; the pages are live |

## Secrets on the disk

*Added on 19 Dec 2026, maintainer's decision.* A disk taken out of a device must give nothing. The secrets a device holds at rest are encrypted with the device's TPM 2.0 where it has one, with systemd's standard tool (`systemd-creds`), without a password and without anything to do or decide. **Precondition and limit:** this protects against a removed disk; it does not protect against someone who starts the device itself from another medium, so the boot order and the firmware password are the school's part.

- **What:** the Wi-Fi connection with its password, the school key (`classroom.json`), the school pairing key (`server.json`) and the device's token of its pairing (`pairing.json`). The admin password is on a device only as hashes anyway. Not encrypted, for good (maintainer's decision of 19 Dec 2026): what only the school server role holds, that is its accounts, Samba's database, the server's and caches' TLS keys and the pupils' files. The school server belongs in a locked room. Its ordinary device secrets (the four above) are encrypted like on any device. The SSH host key is left out.
- **How:** `systemd-creds encrypt --with-key=tpm2 --tpm2-pcrs=`: the key never leaves the TPM, and the result is bound to no PCR, so firmware, dbx, boot loader and system updates and switching Secure Boot change nothing. Not `host+tpm2`: the host key lies on the same disk and adds nothing against its removal, and the installer could not encrypt for the installed system. Signed PCR policies would need a unified kernel image, which the image does not have. A secret file `PATH` is stored as `PATH.cred` (Base64 text, mode 0600) instead of `PATH`; one module, `goldfish_secrets.py`, reads and writes them for all programs. Only root reads them.
- **Wi-Fi:** the connection is stored as `/etc/goldfish/wifi.nmconnection.cred`. `goldfish-secrets.service` runs at every boot before NetworkManager and writes it to `/run/NetworkManager/system-connections/` (memory; a directory NetworkManager reads connections from), so the password is never in `/etc/NetworkManager/`.
- **Without a TPM 2.0** everything is as before: plain files, readable by root only, and everything works.
- **Installation:** on a device with a TPM 2.0 the installer encrypts the files with secrets it leaves for the first boot (`admin.json`, `network.json`, `classroom.json`, `server.json`) in memory and writes only the encrypted form to the new disk; the first boot opens them in memory. These secrets are then never on the disk in plain form. Without a TPM 2.0 they are plain for the first boot, which overwrites and removes them: on a disk that keeps old blocks elsewhere (an SSD) that is not a guarantee.
- **Installed devices** are migrated at boot: `goldfish-secrets.service` encrypts the plain files and overwrites and removes them. Blocks of the earlier plain files may remain on the disk; whoever needs certainty installs the device again or changes the Wi-Fi password and the keys.
- **Lost TPM** (cleared in the firmware, which some firmware updates do, or another main board): the files no longer open and count as missing. The device starts to the desktop as one without Wi-Fi, school key and pairing; no unit fails; the admin password still works (it is not one of these files). The page *USB stick* of *Device setup* brings all three back, by cable or without network. The school server cannot give them back, because the pairing is lost too.
- **Done when (VM test `secrets-test.sh`, with swtpm as the TPM 2.0):** on a VM with a TPM, after reading the stick (`goldfish-apply-setup --package`, as the page *USB stick* does), NetworkManager has the Wi-Fi connection with its password, the classroom management has the school key, the device pairs and reports, also after a restart; the raw disk of the stopped VM holds none of the four secrets, while the same search finds one on the disk of a VM without a TPM; with an emptied TPM the VM starts to the desktop, the admin password works, and reading the stick restores everything; a VM without a TPM behaves as before; a VM installed with the previous image, with plain secrets, has everything encrypted after the first boot of the update and still works. The stick test in mode `tpm` installs on a VM with a TPM: the raw disk holds neither the admin password nor the Wi-Fi password.

## Installer stick

One USB stick installs every device: boot from it, answer two questions, and the rest runs unattended. GitHub Actions builds the stick as a single file, `goldfish-installer-<version>.img`, which is written to a USB stick with Rufus, balenaEtcher or Fedora Media Writer.

*Maintainer's instruction of 12 December 2026:* there are two downloads: the full stick as described here, and a small network stick, `goldfish-netinstaller-<version>.img.xz` (one file, below 2 GiB), with the same installer and `GOLDFISH` partition but without the image, whose boot menu offers only *Install over the network*.

### The GOLDFISH partition

The stick carries a small FAT32 partition named `GOLDFISH` that Windows, macOS and Linux show as a normal drive. It holds the school's configuration and collects the inventory.

*Changed on 16 December 2026 (configuration version 2, maintainer's decision):* the settings are no longer one `goldfish.env` but a **configuration package**: one JSON file per topic, all optional (a missing file means the default, or the feature is off), plain files at the top level of the drive, unknown files ignored, each object file with `"version": 1`. Earlier sticks with `goldfish.env` are not read by the new installer; devices installed with them convert their settings once, automatically, at the first boot of the new image, without any change in behaviour. *Technical note (17 Dec 2026, maintainer's decision):* this conversion is not explained in the user documentation (README user sections, website); it stays in the code, its test and one sentence of the release notes. *Technical note (17 Dec 2026):* each image carries the label `io.github.wi-wissen.goldfish-os.config-version`, the file format it reads; the installer refuses, before erasing anything, an image whose number is lower than the format it writes. The number rises only with a breaking change of the format, so an older stick keeps working with newer images.

| File | Content | Without it |
| --- | --- | --- |
| `device.json` | room and number of one device | the installer asks |
| `network.json` | Wi-Fi name, its password, hidden or not; kept on the device without the password, which only the Wi-Fi connection holds (root only; encrypted with the device's TPM 2.0 where it has one, see "Secrets on the disk") (*changed on 17 Dec 2026, maintainer's decision: the Wi-Fi password moved here from `secrets.json`*) | network cable only; without the password the installer asks |
| `admin.json` | the admin password; never stored on the device beyond the account and the boot menu, never shown or logged (*changed on 17 Dec 2026, maintainer's decision: replaces `secrets.json`*) | the installer asks |
| `apps.json` | Flatpak IDs and `.flatpakref` sources added to or removed from the image's app list, or a list replacing it | the image's list (`config/flatpaks.list`) |
| `desktop.json` | Firefox bookmarks, the wallpaper (a picture next to the file), pointer speeds (override `TOUCHPAD_SPEED`/`MOUSE_SPEED` of `school.env`), the layout (`taskbar` or `dock`) | no bookmarks, the image's wallpaper, the school's speeds, the taskbar |
| `rooms.json` | the school's rooms (the installer shows them as information above the room question; the room is typed, and any other valid name is another room; *maintainer's decision of 17 Dec 2026: no numbered list*) and their printers (driverless IPP; a room not in the list gets `default_printers`); while it lists printers, automatic printer discovery is off (a file with rooms only leaves it on); unknown keys in a room are ignored so that later versions can add to rooms (*changed on 17 Dec 2026, maintainer's decision: replaces `printers.json`*) | the room is typed; automatic printer discovery |
| `netdrives.json` | network drives for the sign-in window "Meine Dateien" (see "Optional feature: My files"); checked with the same rules as that window | no network drives, the window does not start |
| `server.json` | the school pairing key, the device name of the school server (see "Version 4 feature: School server") | no pairing from the stick; no role from the stick |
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
- Each build gets the version `YYYY.MM.DD.N` and is pushed as `:build-<version>`; once it passed the VM test the same digest gets its version tag and becomes `ghcr.io/wi-wissen/goldfish-os:testing`, so a version tag always names a tested image. *Changed on 20 December 2026, maintainer's decision (update channels, below):* before, it became `:latest`.
- Version, build date and Git commit are written to `/usr/lib/os-release` and to the image labels.

### On the device

1. Two minutes after boot, and then every three hours, the device asks the registry for a newer image of its update channel (below). The check transfers a few kilobytes.
2. A newer image is downloaded in the background and staged with `bootc upgrade`.
3. The user sees the notification "Update bereit – bitte neu starten" ("Update ready – please restart").
4. The next restart boots the new version. The device never restarts by itself.

The previous version stays on the disk and can be chosen in the boot menu. bootc's own timer, which would restart the machine automatically, is disabled.

*Maintainer's instruction of 12 December 2026:* downloads are spread, so that a school with many devices on one internet line does not download everything at the same moment. The image download (step 2) and the daily app update each wait a random time of up to 30 minutes (`UPDATE_RANDOM_DELAY`, `APPS_UPDATE_RANDOM_DELAY` in `school.env`); the check in step 1 still runs within minutes after boot and only reads the image's manifest. The first installation of the apps is not delayed. Device Info has a button "Check for updates now" ("Jetzt nach Updates suchen") that starts the image update and the app update at once, in both accounts and without a password, and shows the result. A second press within five minutes starts nothing and says when the next check is possible.

### Update channels

*Maintainer's decision of 20 December 2026.* Each device follows one of three channels; the same image digest moves from one tag to the next, nothing is rebuilt, and there is no staged rollout.

| Channel | In *Device setup* | Tag | Moved by |
| --- | --- | --- | --- |
| `stable` | *Stabil* | `:latest`, the same image as `:stable` | a stable release of the installer stick: started by hand by the maintainer with the version tested on real hardware, it gives that image (by digest) the tags `:stable` and `:latest` |
| `testing` | *Test* | `:testing` | every build on `main` that passed the VM test |
| a fixed version, for example `2026.12.20.1` | *Feste Version* | `:<version>` | never |

- **Without a school server** the channel is `"updates"` in `device.json` (default: the channel of the stick, see below), set on the stick or by the admin in *Device setup*, page *Gerät*, group *Updates*: combo row *Kanal* and, only for *Feste Version*, combo row *Version* with the 20 newest tested versions of the registry, newest first (version tags that have a `:build-<version>` too; this leaves out version tags that builds got before their test until 20 December 2026).
- **With a school server** the channel is set only on the server: in *Device setup* on the server, page *Server*, group *Updates* (one channel for the school) and *Räume mit anderem Kanal* (rooms, by the room part of the device name, that follow another channel). Kept in `/var/lib/goldfish-server/settings.json` and in its backup. A paired device gets the channel of its room in the answer to its report, which runs before every update check; on the page *Gerät* it shows the group *Updates* read-only, with no override per device. The page *Geräte* of the app *Schulserver* shows version and channel of each device.
- **On the device** `goldfish-update` follows the channel's tag: when the tag differs from the one bootc follows, with `bootc switch` (also to an older version), otherwise with `bootc upgrade`, which on a version tag finds nothing new.
- **Caches** serve every tag their devices ask for; zot checks a tag against the registry at each request and keeps tags pulled in the last 30 days.
- **The stick decides the first channel** (*maintainer's decision of 22 December 2026*): a release tag with `-alpha`, `-beta` or `-rc` is a pre-release, its sticks hold the image of `:testing`, and devices installed from them follow `testing`. A release tag without suffix is a stable release, made only by hand with the version tested on real hardware, and its devices follow `stable`. An `updates` in the stick's `device.json` wins over both.

### Seeing the version

- **Settings → About** shows "Goldfish OS" with the version.
- **Device Info** (in the start menu, both accounts) shows device name, running version, build date, time of the last update check, and whether an update is waiting for a restart; its button "Check for updates now" checks and downloads at once.

To confirm a rollout, compare the version in Device Info with the version the channel's tag points to.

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
- `test-vm`, job `server` (version 4, school server and caches): installs the image and runs a server VM and a device VM (up to four VMs with caches) on one virtual network (a bridge on the runner with DHCP and NAT, cut per VM by the test); it runs the check of each stage of the school server, including the cache's fallback with the server VM stopped. *Testing rule of the maintainer:* every function of the school server must run completely in virtual machines on GitHub; a test on real hardware is only the additional test, and a stage is not done because it worked on hardware.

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

### School server, on real hardware (additional test)

- [ ] One PC with the school server role on cable; a laptop pairs over Wi-Fi by mDNS and the codes match.
- [ ] A cache PC in a room: an app update and an image update on a device of that room come from it; with the cache switched off they come from the internet.
- [ ] A pupil and a teacher sign in through *Meine Dateien*, change their first password, save a LibreOffice file in their folders, and appear in the space overview.
- [ ] A teacher signed in on a laptop locks the pupil laptops in *Klassenraum*; after sign-out it asks for the admin password again.
- [ ] Wake-on-LAN from *Geräte* switches on a PC that was off.

## References

- [Universal Blue image-template](https://github.com/ublue-os/image-template): starting point for the build and disk-image workflows
- [bootc: accessing registries and offline updates](https://www.mankier.com/7/bootc-registries-and-offline): registry configuration and mirrors
- [bootc-upgrade manual page](https://mankier.com/8/bootc-upgrade): staging and applying updates
- [Red Hat installer boot options](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/10/install-debug_boot_options): `rd.live.ram` for running the installer from memory
- [Dash to Panel](https://extensions.gnome.org/extension/1160/dash-to-panel/): taskbar extension
- [Dash to Dock](https://micheleg.github.io/dash-to-dock/): dock extension of the layout "dock"
- [Blur my Shell](https://github.com/aunetx/blur-my-shell): static blur behind dock and top bar in the layout "dock"
- [Tiling Assistant](https://github.com/ubuntu/Tiling-Assistant): window tiling, maintained by Ubuntu
- [adw-gtk3](https://github.com/lassekongo83/adw-gtk3): GTK 3 theme and its Flatpak variant
- [Intos](https://github.com/muglug/intos): metric-compatible replacement for Aptos
- [Flatpak desktop integration](https://docs.flatpak.org/en/latest/desktop-integration.html): how Flatpak apps see host fonts
- [Mozilla policy templates](https://mozilla.github.io/policy-templates): Firefox `policies.json` reference
- [Flathub](https://flathub.org): source of the desktop apps
- [FlatPark](https://flatpark.org/apps/app.concat.editor/): source of the Concat package
- [Pexels licence](https://www.pexels.com/license/): terms for the wallpaper photo
