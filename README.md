# Goldfish OS

Goldfish OS is a Linux system for shared school computers that forgets everything a
user did as soon as the machine restarts. It is a bootable container image (bootc)
based on Fedora Silverblue with GNOME, built by GitHub Actions and published on the
GitHub Container Registry.

The full specification is [docs/SPEC.md](docs/SPEC.md).

> **Status:** early development. The build pipeline, the system behaviour
> (accounts, reset at boot, updates, Device Info, admin tools), the desktop and the
> apps are in place. The installer stick follows in a later stage. Do not install it
> on school computers yet.

## Image

```
ghcr.io/wi-wissen/goldfish-os:latest
ghcr.io/wi-wissen/goldfish-os:<version>
```

Every push to `main` and every manual run of the workflow
[`build-image`](.github/workflows/build-image.yml) on `main` builds a new image. Pushes
that only change the website (`site/`), the documentation (`docs/`), this README or the
VM test do not create a new image version. A manual run on another branch only builds
and checks the image. Its version has the form `YYYY.MM.DD.N` (UTC date, `N` counts the
builds of that day).

Devices follow `:latest`, so an image becomes `:latest` only after it passed the VM
test:

1. The image is built and pushed as `:<version>`.
2. The VM test ([`test-vm`](.github/workflows/test-vm.yml)) installs that version in a
   virtual machine and checks it.
3. If the test passed, `:latest` is moved to that version.

If the test fails, `:latest` stays on the previous version; the version tag of the
failed build stays in the registry but no device installs it. Nothing is pushed or
released if `main` has received a change to the image in the meantime (that commit gets
its own build), or if an old run is started again. Commits that build no image (the
`paths-ignore` list of the workflow: website, documentation, README, VM test) do not
stop the release; [`.github/main-unchanged.sh`](.github/main-unchanged.sh) decides this
and reads that list from the workflow file.

The version, the build date and the Git commit are recorded

- in `/usr/lib/os-release` as `IMAGE_VERSION`, `GOLDFISH_VERSION`,
  `GOLDFISH_BUILD_DATE` and `GOLDFISH_GIT_COMMIT`, and
- in the image labels `org.opencontainers.image.version`, `.created` and `.revision`.

## How a device works

| What | Where |
| --- | --- |
| Shared account `schule`: logs in automatically, no password, no sudo | `system/usr/lib/sysusers.d/goldfish.conf`, `system/etc/gdm/custom.conf` |
| Its home is deleted and rebuilt from `config/home-template/` at every boot, before `systemd-logind` and the login screen start; files of `schule` elsewhere, entries in `/var/tmp` of any user other than root and admin, the network connections `schule` made for itself (Wi-Fi networks and hotspots it joined; connections of root and admin stay), paired Bluetooth devices, colour profile assignments and crash dumps are removed too | `goldfish-reset-home.service` |
| If the reset or the first-boot setup fails, the login screen does not start: `schule` is never logged in into an old home. The text console shows a message in English and German, and `admin` can log in there | `gdm.service.d/goldfish.conf`, `goldfish-boot-failure@.service` |
| What `schule` may not do (install system software, firmware, lingering services, system network settings, firewall changes, system-wide colour profiles, Device setup, setting a password or changing accounts in *Settings → Users*) | `system/usr/share/polkit-1/rules.d/10-goldfish.rules` |
| Account of `schule` restored at every boot: a password set some other way is locked again (`!*`), extra groups are removed, home directory and shell are reset; SSH is not enabled | `goldfish-reset-home` |
| Account `admin` (member of `wheel`), device name, Wi-Fi, Firefox bookmarks | `goldfish-apply-setup`, run once at the first boot with the installer's `goldfish.env`, and by the admin tool *Device setup* |
| Boot menu password: editing a boot menu entry or opening the GRUB command line asks for the user name `root` and the admin password; starting an entry (also the previous version) needs no password. At the boot menu the keyboard always has the US layout: on a German keyboard y and z are swapped and most symbols are on other keys. If the password cannot be written, the first boot still goes on with a warning in the journal | `goldfish-apply-setup` writes `/boot/grub2/user.cfg` whenever the admin password is set |
| Updates: two to five minutes after boot the device checks whether a newer image exists (`bootc upgrade --check`, a few kilobytes, no download). The download: two minutes after boot and every `UPDATE_INTERVAL`, each time after a random delay of up to `UPDATE_RANDOM_DELAY` (default 2h, drawn anew each time), `bootc upgrade` stages a newer image; it becomes active at the next restart, the device never restarts by itself. The delay keeps many devices on one internet line (a classroom switched on in the same minute) from downloading at the same moment | `goldfish-update-check.timer`, `goldfish-update.timer`, `goldfish-update.service`, `build/update-timers.sh`; admin tool *Update now* |
| Device name, running version, last update check, waiting update (or a found update still to be downloaded); the button *Check for updates now* (also a menu action) runs the image update and the app update at once, in both accounts without a password, and shows the result. A polkit rule allows `schule` and the members of `wheel` exactly `start` of `goldfish-check-now.service`, which starts both update services and waits for them; a press while a check runs waits for that check, and within five minutes after a check nothing is started again (the window says when the next check is possible), so repeated presses cause no further downloads | *Device Info* (`goldfish-device-info`, also `--text`, `--json` and `--check-updates [--text]`), `goldfish-check-now.service`, `goldfish-check-now`, `10-goldfish.rules` |
| Taskbar (Dash to Panel, Fedora RPM) and start menu on the Super key (ArcMenu, pinned release from extensions.gnome.org); window buttons, theme; no suspend on mains power, also not with the lid closed (`config/lid-switch.conf`, a logind drop-in: `HandleLidSwitchExternalPower=ignore`; on battery a closed lid suspends; maintainer's instruction of 13 Dec); defaults for every account in `config/dconf/local.d/`. No lock screen and the locked settings only for `schule` (`config/dconf/schule.d/`, selected by `/run/dconf/user/1000`, which the account cannot override); `admin` keeps GNOME's lock screen | `build/50-desktop.sh`, `config/dconf/`, `goldfish-reset-home` |
| Wallpaper: `WALLPAPER` from `school.env`, or the device's own `/etc/goldfish/wallpaper.jpg` from the installer stick (a JPEG or PNG of at most 20 MB; *Device setup* can switch back to the default) | `goldfish-wallpaper.service` (links `/run/goldfish/wallpaper.jpg`) |
| System language, further languages, keyboard (`KEYMAP=layout` or `layout-variant`, for example `ch-fr`), time zone from `school.env` | `build/40-language.sh`, `build/keyboard.sh` |
| Replacement fonts (Liberation, Carlito, Caladea, Intos for Aptos) | `build/60-fonts.sh`, `build/intos.sha256` |
| Printers found in the network (CUPS, Avahi, cups-browsed), optionally only from known addresses (`config/printer-discovery.conf`); CUPS keeps no history of finished jobs | `build/50-desktop.sh` |
| Firewall: own default zone `goldfish`, which lets in only mDNS, DHCPv6, LocalSend (53317) and Network Displays (Miracast 7236/tcp and 7250/tcp; for Chromecast the TCP ports 32768-60999 from private networks, because the stream is served on a random port). Remote desktop and file or media sharing are not installed | `system/usr/lib/firewalld/zones/`, `build/30-system.sh`, `build/20-remove-packages.sh` |
| Goldfish logo in Settings -> About and on the boot screen; Fedora's logos are replaced by `generic-logos` | `build/80-branding.sh` |
| Apps: installed system-wide from `config/flatpaks.list` at the first boot, after the network is up, with a progress notification; offline or interrupted, the service tries again after one minute, then with growing pauses up to one hour; apps removed from the list are uninstalled first, so an app that cannot be installed does not hold that up (apps installed by hand stay); if apps are missing, the users get one notice per day at most; daily `flatpak update` in the background, after a random delay of up to `APPS_UPDATE_RANDOM_DELAY` (default 2h; a run missed while the device was off follows after the next boot, also delayed; the first installation is not delayed); Flathub without filter, Flatpak languages from `LANGUAGES`, overrides from `config/flatpak-overrides/` | `goldfish-apps.service`, `goldfish-apps-update.timer`, `goldfish-apps`; the build checks every entry at its source (`build/70-apps.sh`); a `.flatpakref` entry is installed from its copy in `config/flatpakrefs/`, and the build fails if the copy differs from the file at the URL |
| Default apps for PDFs, pictures, videos, office files | `config/mimeapps.list` (installed as `/etc/xdg/mimeapps.list`) |
| Firefox: uBlock Origin, Unhook, QR Beam and I still don't care about cookies force-installed (the buttons of uBlock Origin, Unhook and the cookie extension in the toolbar; QR Beam's button is in the address bar of web pages; the cookie extension answers cookie banners, because every site would ask again after cookies are deleted on close, and its button switches it off for a site it breaks; maintainer's instruction of 13 Dec), uBlock filter lists, start page, no password saving, no autofill of payment cards and addresses, no primary password, no Firefox Relay or password generator; when Firefox is closed it deletes cookies and site data, active logins, history (with downloads), form data and cache (site permissions are kept: they are the same for every user of the account and gone at the next boot anyway; bookmarks, start page and the extensions' own data are not affected); no automatic translation offer for English pages (other languages are still offered; the translate button in the address bar stays, see Known limits); no extensions besides those of the policy (`ExtensionSettings` `"*"` blocked, Firefox's built-in new tab page allowed by name) and no `about:config`; after a crash or a killed Firefox the tabs do not come back, and closing the last window quits without asking; no account (sign-in/sync) button in the toolbar (`DisableAccounts`); the device's bookmarks in the bookmarks toolbar, shown only on the start and new tab page (`DisplayBookmarksToolbar` `newtab`; without bookmarks the toolbar stays hidden, `never`) (maintainer's instruction of 13 Dec); new tab page with the search box only (no shortcuts, highlights, stories or sponsored entries, locked; no sponsored suggestions in the address bar); default search engine "DuckDuckGo Schule" from the `SearchEngines` policy, sending DuckDuckGo's settings as POST data with every search (`km=m` centred, `k1=-1` no ads, `kax kak kaq kao kap kau kpsb=-1` no reminders, `kg=p` POST, so the search term is not in the address or the history), Firefox's own DuckDuckGo entry hidden; no telemetry; Firefox comes from Flathub (`org.mozilla.firefox`, installed with the other apps at the first boot); the language packs of `LANGUAGES` come with it (`org.mozilla.firefox.Locale`) and are allowed by name in the policy during the build | `config/firefox/policies.json`, on the device in the Flatpak's extension point `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json` (root only; Firefox reads it as `/app/etc/firefox/policies/policies.json`); the device's bookmarks are merged in by `goldfish-apply-setup` |
| Firefox profile of `schule` with the extensions already installed and the Unhook switches set: generated during the build by starting Flathub's Firefox build once (in a build stage, at `~/.var/app/org.mozilla.firefox/config/mozilla/firefox`, the place the Flatpak uses), then part of the home template. Deviation from the specification, which puts the Unhook switches into the profile in `home-template`: the profile is not in the repository; the switches are kept in `extension-settings.json` and written into the generated profile, and the build fails if Unhook has no setting of that name | `build/firefox-profile.sh` (build stage) and `build/75-firefox.sh`, switches in `config/firefox/extension-settings.json`; the build log lists the versions of Firefox and of the extensions in the template |
| Login keyring of `schule` without a password (plain format), so that apps storing a secret do not ask for a keyring password; its content is gone at the next boot | `config/home-template/.local/share/keyrings/login.keyring` |
| Parabolic (Video Downloader) starts without its copyright notice: Parabolic imports this `config.json` into its own database at the first start and deletes it | `config/home-template/.var/app/org.nickvision.tubeconverter/config/Nickvision Parabolic/config.json` |
| LibreOffice: tabbed interface (neutral background instead of the blue/green/orange module colour), German UI, ODF by default and Microsoft formats kept without questions, Aptos/Calibri/Cambria replacement table, no first-start dialogs | `config/home-template/.var/app/org.libreoffice.LibreOffice/…/registrymodifications.xcu` |

Units, scripts and tools are in `system/`, which mirrors the file system of the image
(`system/usr/bin/x` becomes `/usr/bin/x`). Device state lives in `/etc` and `/var` and
survives updates: `/etc/hostname`, the admin account, the NetworkManager connection
`goldfish-wifi`, `/etc/goldfish/device.env` (non-secret settings),
the Firefox policy in `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/`, `/var/lib/goldfish/update-state.json`, the
Flatpak apps in `/var/lib/flatpak` (with `/var/lib/goldfish/apps-state.json`) and the
boot menu password in `/boot/grub2/user.cfg`.

A device follows `IMAGE` from `config/school.env` with the tag `:latest`. The optional file
`/etc/goldfish/update-image` replaces that on one device: it holds a full image reference,
for example `ghcr.io/wi-wissen/goldfish-os:2026.12.12.3`, and `goldfish-update` switches
the device to it (with `bootc switch`) at the next check. The VM test uses it to point the
device to a local registry. Delete the file to return to `:latest`.

The installer leaves its settings for the first boot in `/var/lib/goldfish/setup/`
(`goldfish.env`, optionally `wallpaper.jpg`). It must create this directory with mode
`0700`, owned by root, because `goldfish.env` holds passwords; the first-boot setup
overwrites its files (`shred`) and deletes it after it has applied the settings. The
overwrite is best effort: on an SSD the old blocks may survive until the disk reuses them.

`school.env` and `goldfish.env` are read as text, never run as shell code. Values with
spaces or ` #` belong in quotes; without quotes, ` #` starts a comment. The full rules
are in [`env-value`](system/usr/libexec/goldfish/env-value), the shell helper that the
build, the workflows and the device use; the Python tools follow the same rules.

The workflow [`test-vm`](.github/workflows/test-vm.yml) installs every pushed image in a
virtual machine and checks this behaviour; its screenshots are attached to the run.

## Installer stick

The workflow [`build-stick`](.github/workflows/build-stick.yml) builds two stick images
with [`installer/build-stick.sh`](installer/build-stick.sh), from the same live system
and with the same `GOLDFISH` drive and questions:

| Download | Content | Boot menu | Use it when |
| --- | --- | --- | --- |
| `goldfish-installer-<version>.img.xz.001`, `.002` (full stick: 3.2 GiB to download, 4.1 GiB on the stick, USB stick of 8 GB or more) | the installer and the Goldfish OS image | *Install from this stick* (default), *Install over the network* | the device has no network during the installation, or the network is slow |
| `goldfish-netinstaller-<version>.img.xz` (network stick: one file of 650 MiB, 1.3 GiB on the stick, USB stick of 2 GB or more) | the installer only | *Install over the network* | the device has a cable or the Wi-Fi from `goldfish.env` during the installation; quick to download and to write onto several sticks |

`SHA256SUMS` covers all files of both downloads. The workflow tests the sticks in
virtual machines: the full stick installs from the stick, unattended; the network stick
installs over the network with the stick pulled after the questions, and it refuses a
forced installation from the stick. It runs when started by hand (optionally with an
image version; empty means the version of `:latest`) and when the installer changes,
not after every image build: installed devices update themselves.

Both sticks have a GPT partition table and boot on x86-64 UEFI, also with Secure Boot
(Fedora's signed shim, GRUB and kernel):

| Partition | Content |
| --- | --- |
| 1 `GOLDFISH`, FAT32, type "Microsoft basic data", 512 MiB | The drive Windows, macOS and Linux show: `goldfish.env.example`, the school's `goldfish.env`, optional `wallpaper.jpg`, `inventory.csv` |
| 2 EFI system partition, FAT32 | Boot loader at `EFI/BOOT/BOOTX64.EFI`, boot menu (`EFI/BOOT/grub.cfg`), kernel and initramfs of the installer |
| 3 `GOLDFISH-SYS`, ext4, type "Linux filesystem", sized to its content | The installer's live system (`LiveOS/squashfs.img`), `image.env` and, on the full stick only, the Goldfish OS image as an OCI directory (`oci/`, layers and digests exactly as in the registry) |

Windows gives a drive letter only to the "basic data" partition, so it shows just the
`GOLDFISH` drive; the EFI system partition and the Linux partition get no drive letter
and stay hidden. Windows 10 1703 and later show several partitions of a USB stick. If
the drive is renamed in Windows, the installer still finds it as the stick's first
partition.

The installer is a small Fedora live system ([`installer/Containerfile`](installer/Containerfile),
the script [`goldfish-installer`](installer/rootfs/usr/libexec/goldfish-installer/goldfish-installer)),
not Goldfish OS itself. It runs from memory, asks on the text console in the language
of the first entry of `LANGUAGES` (German or English) with the keyboard `KEYMAP`, and
installs with `bootc install to-disk`:

1. It copies `goldfish.env` (also `goldfish.env.txt`) and `wallpaper.jpg` from the
   stick into memory. Without `goldfish.env` it asks for the Wi-Fi and the admin
   password. It stops before erasing anything if a value would make the first boot fail:
   it runs the device's own checks (`check()` of `goldfish-apply-setup`, copied into the
   live system when the stick is built), and it also stops for the example password,
   a file saved as UTF-16 and an unquoted value that a ` #` cuts short.
2. It asks for room and number (letters and digits), unless the kernel arguments
   `goldfish.room=` and `goldfish.number=` give them.
3. It chooses the target, always a whole internal disk: never the stick, a USB,
   removable or hot-pluggable disk (Thunderbolt and USB4 enclosures, if the firmware
   marks their ports as external, as the kernel expects), a read-only disk, a memory
   card or a disk below 20 GB. If there is none, it stops without changing anything. If
   there are several, it lists them with model, size and connection (NVMe before SATA
   before eMMC, then by name) and asks for the number of the disk to erase; there is no
   default, also not in an unattended installation. Then it shows the device name and
   the target disk for five seconds; any key cancels.
4. *Install over the network* only: it connects by cable, or without a cable with the
   Wi-Fi from `goldfish.env`, sets the clock from the internet (`chronyd -q`, at most
   about 20 seconds; NTP blocked in the network only means the firmware's clock is
   used), and asks the registry which version `IMAGE:latest` is. If the registry's
   certificate is refused because the clock is wrong, the screen says so.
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
   `IMAGE:latest` from the registry afterwards, and the first update check downloads
   nothing if that is still the installed version.
7. It leaves `goldfish.env` (byte for byte, plus `ROOM` and `NUMBER`) and
   `wallpaper.jpg` in `/var/lib/goldfish/setup/` for the first boot.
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

`goldfish.env` on the stick holds `ADMIN_PASSWORD`, `WIFI_SSID`, `WIFI_PASSWORD`,
optionally `WIFI_HIDDEN=yes` for a network that does not announce its name, and
`BOOKMARKS` (see [`goldfish.env.example`](installer/stick/goldfish.env.example)). The
Wi-Fi connection uses WPA personal (`key-mgmt=wpa-psk`), with which NetworkManager also
uses WPA3 (SAE) when the Wi-Fi card supports it, so WPA2, mixed WPA2/WPA3 and WPA3-only
networks work; the password has 8 to 63 characters in every case.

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
- `goldfish.env` may also hold `WIFI_HIDDEN`.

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
- **Firefox from Flathub instead of the RPM** (trial of 13 December 2026, VM test on
  the branch `claude/kind-johnson-xwvbgz`). Firefox is `org.mozilla.firefox` from
  Flathub, the first entry of `config/flatpaks.list`; the image has no Firefox RPM
  (`build/20-remove-packages.sh` removes Fedora's `firefox` and `firefox-langpacks`).
  - *Policy:* the Flatpak reads `/app/etc/firefox/policies/policies.json` from its
    extension point `org.mozilla.firefox.systemconfig`; `goldfish-apply-setup` writes
    the policy to `/var/lib/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies/policies.json`
    (root:root, not writable by `schule`). Flatpak, by design, prefers an extension of
    the same name in the user's own installation (`~/.local/share/flatpak/extension`,
    or any directory named by `FLATPAK_USER_DIR`), so `schule` could start Firefox with
    a policy of their own. `goldfish-firefox-guard.service` compares the policy each
    running Firefox sees (`/proc/<pid>/root/app/etc/firefox/...`) with the device's
    every 2 seconds and ends a Firefox that sees another one (VM test 20f). With the
    RPM this hole did not exist.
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
  - *Size* (measured in the VM test against main of the same day): the image is only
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
- **Airplane mode stays on.** The device remembers the radio switches over a restart,
  so airplane mode switched on by one user is still on for the next. Switch it off in
  the system menu at the top right of the taskbar.
- **Booting from another stick.** All protection ends if someone starts the computer
  from their own USB stick. Set a firmware (BIOS/UEFI) password and switch off booting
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
  shown) or until the next boot resets the home folder. The tabs do not come back.
- **Word layout.** The VM test checks that LibreOffice uses the replacement fonts for
  Aptos, Calibri and Arial; whether a document keeps exactly the layout it has in Word
  can only be checked at the school, with real documents.
- **Closed laptops.** A laptop closed on battery sleeps and does not download updates.
  A laptop closed on the charger stays on (and warm, as with the school's current
  setup): GNOME and logind do not suspend it. Whether its panel switches off at once
  depends on the laptop; otherwise GNOME blanks it after the idle time. The VM has no
  lid, so this is checked on a real laptop (test plan, "At school").
- **First boot downloads the apps.** Every device downloads its apps and their runtimes
  from Flathub at the first boot: about 2.2 GB, which take about 5.8 GB on the disk
  (VM test of 13 December 2026, `first-boot-size.txt` and `flatpak-sizes.txt` of the
  run). A class of 30 devices switched on for the first time at once loads about 66 GB
  through the school's line. The runtimes are chosen by the apps' developers, so fewer
  are not possible without changing the app list: the list needs GNOME 50 and 51, so
  both GNOME runtimes, both Freedesktop runtimes (25.08 and 26.08), their graphics
  drivers (each also in the `-extra` variant that the codecs extension needs, about
  1.9 GB on the disk together) and both codecs extensions. After the first boot the
  disk of the VM (32 GB) had 13.4 GB in use; the installer's minimum of 20 GB leaves
  room for one more image version (updates) and the shared account's files.

## Repository layout

| Path | Content |
| --- | --- |
| `Containerfile` | Starts from `quay.io/fedora/fedora-silverblue:45`, runs the build steps, then `bootc container lint --fatal-warnings` |
| `build/` | Build steps, run in order by `build/build.sh` |
| `config/` | Everything a school changes: `school.env`, `packages.list`, `flatpaks.list`, `flatpak-overrides/`, `mimeapps.list`, `firefox/`, `flatpakrefs/`, `lid-switch.conf`, wallpaper, `dconf/` (desktop defaults, locks, taskbar and start menu apps), `home-template/`, `printer-discovery.conf` |
| `system/` | Systemd units, scripts and tools shipped in the image |
| `branding/` | Logo files |
| `docs/SPEC.md` | Specification |
| `.github/workflows/` | Build workflow, VM test (with its scripts in `.github/test-vm/`), website |

## For a forking school

Edit the files in `config/`. In `config/school.env`, set `IMAGE` to
`ghcr.io/<your-account>/<your-repository>` in lower case; the workflow pushes there.
After the first build, make the package public on GitHub (package settings, "Change
visibility"), so that devices can pull it without logging in.

- Apps: one Flathub ID or `.flatpakref` URL per line in `config/flatpaks.list`; the build
  fails if an entry does not exist. For a `.flatpakref` URL, put a copy of the file under
  the same name in `config/flatpakrefs/`; devices install from that copy. Taskbar and start menu apps are in
  `config/dconf/local.d/20-goldfish-apps`.
- Firefox: uBlock Origin's regional filter list must match `LANGUAGES` (for `de`:
  `DEU-0`); the build fails and names the missing list otherwise. The list tokens are
  the keys of uBlock Origin's `assets.json`. The Unhook switches are in
  `config/firefox/extension-settings.json`.
- LibreOffice: its settings are in
  `config/home-template/.var/app/org.libreoffice.LibreOffice/config/libreoffice/4/user/registrymodifications.xcu`
  (for example the icon theme, `SymbolStyle`, or the background of the tabbed bar,
  `NotebookbarColorTransparency`: 255 neutral, 150 LibreOffice's coloured default). Its UI and spelling language follow the
  system language.

## Building locally

With Podman in the repository directory:

```
podman build -t localhost/goldfish-os:dev .
```

A local build carries the version `dev`.

## Licence and credits

Goldfish OS is licensed under the [Apache License 2.0](LICENSE). The build workflow is
based on the Universal Blue [image-template](https://github.com/ublue-os/image-template).
The wallpaper credit is in [config/WALLPAPER-CREDITS.md](config/WALLPAPER-CREDITS.md).
