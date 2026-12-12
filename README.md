# Goldfish OS

Goldfish OS is a Linux system for shared school computers that forgets everything a
user did as soon as the machine restarts. It is a bootable container image (bootc)
based on Fedora Silverblue with GNOME, built by GitHub Actions and published on the
GitHub Container Registry.

The full specification is [docs/SPEC.md](docs/SPEC.md).

> **Status:** early development. The build pipeline and the system behaviour
> (accounts, reset at boot, updates, Device Info, admin tools) are in place. The
> desktop, the apps and the installer stick follow in later stages. Do not install it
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
released if `main` has moved on to a newer commit in the meantime. A newer image commit
gets its own build; after a commit that builds no image (for example a README change),
start the workflow by hand to release the current state.

The version, the build date and the Git commit are recorded

- in `/usr/lib/os-release` as `IMAGE_VERSION`, `GOLDFISH_VERSION`,
  `GOLDFISH_BUILD_DATE` and `GOLDFISH_GIT_COMMIT`, and
- in the image labels `org.opencontainers.image.version`, `.created` and `.revision`.

## How a device works

| What | Where |
| --- | --- |
| Shared account `schule`: logs in automatically, no password, no sudo | `system/usr/lib/sysusers.d/goldfish.conf`, `system/etc/gdm/custom.conf` |
| Its home is deleted and rebuilt from `config/home-template/` at every boot, before `systemd-logind` and the login screen start; files of `schule` elsewhere (for example `/var/tmp`), its network connections, paired Bluetooth devices and crash dumps are removed too | `goldfish-reset-home.service` |
| If the reset or the first-boot setup fails, the login screen does not start: `schule` is never logged in into an old home. The text console shows a message in English and German, and `admin` can log in there | `gdm.service.d/goldfish.conf`, `goldfish-boot-failure@.service` |
| What `schule` may not do (install system software, firmware, lingering services, system network settings, Device setup) | `system/usr/share/polkit-1/rules.d/10-goldfish.rules` |
| Account `admin` (member of `wheel`), device name, Wi-Fi, Firefox bookmarks | `goldfish-apply-setup`, run once at the first boot with the installer's `goldfish.env`, and by the admin tool *Device setup* |
| Boot menu password: editing a boot menu entry or opening the GRUB command line asks for the user `root` and the admin password; starting an entry (also the previous version) needs no password | `goldfish-apply-setup` writes `/boot/grub2/user.cfg` whenever the admin password is set |
| Updates: two minutes after boot and every `UPDATE_INTERVAL`, `bootc upgrade` stages a newer image; it becomes active at the next restart, the device never restarts by itself | `goldfish-update.timer`, `goldfish-update.service`; admin tool *Update now* |
| Device name, running version, last update check, waiting update | *Device Info* (`goldfish-device-info`, also `--text` and `--json`) |
| Taskbar (Dash to Panel, Fedora RPM) and start menu on the Super key (ArcMenu, pinned release from extensions.gnome.org); window buttons, theme, no lock screen; defaults and locks | `build/50-desktop.sh`, `config/dconf/` |
| Wallpaper: `WALLPAPER` from `school.env`, or the device's own `/etc/goldfish/wallpaper.jpg` from the installer stick | `goldfish-wallpaper.service` (links `/run/goldfish/wallpaper.jpg`) |
| System language, further languages, keyboard, time zone from `school.env` | `build/40-language.sh` |
| Replacement fonts (Liberation, Carlito, Caladea, Intos for Aptos) | `build/60-fonts.sh`, `build/intos.sha256` |
| Printers found in the network (CUPS, Avahi, cups-browsed); firewall open for mDNS and LocalSend (53317) | `build/50-desktop.sh` |

Units, scripts and tools are in `system/`, which mirrors the file system of the image
(`system/usr/bin/x` becomes `/usr/bin/x`). Device state lives in `/etc` and `/var` and
survives updates: `/etc/hostname`, the admin account, the NetworkManager connection
`goldfish-wifi`, `/etc/goldfish/device.env` (non-secret settings),
`/etc/firefox/policies/policies.json`, `/var/lib/goldfish/update-state.json` and the boot
menu password in `/boot/grub2/user.cfg`.

A device follows `IMAGE` from `config/school.env` with the tag `:latest`. The optional file
`/etc/goldfish/update-image` replaces that on one device: it holds a full image reference,
for example `ghcr.io/wi-wissen/goldfish-os:2026.12.12.3`, and `goldfish-update` switches
the device to it (with `bootc switch`) at the next check. The VM test uses it to point the
device to a local registry. Delete the file to return to `:latest`.

The installer leaves its settings for the first boot in `/var/lib/goldfish/setup/`
(`goldfish.env`, optionally `wallpaper.jpg`). It must create this directory with mode
`0700`, owned by root, because `goldfish.env` holds passwords; the first-boot setup
deletes it after it has applied the settings.

`school.env` and `goldfish.env` are read as text, never run as shell code. Values with
spaces or ` #` belong in quotes; without quotes, ` #` starts a comment. The full rules
are in [`env-value`](system/usr/libexec/goldfish/env-value), the shell helper that the
build, the workflows and the device use; the Python tools follow the same rules.

The workflow [`test-vm`](.github/workflows/test-vm.yml) installs every pushed image in a
virtual machine and checks this behaviour; its screenshots are attached to the run.

## Repository layout

| Path | Content |
| --- | --- |
| `Containerfile` | Starts from `quay.io/fedora/fedora-silverblue:45`, runs the build steps, then `bootc container lint --fatal-warnings` |
| `build/` | Build steps, run in order by `build/build.sh` |
| `config/` | Everything a school changes: `school.env`, `packages.list`, `flatpaks.list`, wallpaper, `dconf/` (desktop defaults and locks), `home-template/` |
| `system/` | Systemd units, scripts and tools shipped in the image |
| `branding/` | Logo files |
| `docs/SPEC.md` | Specification |
| `.github/workflows/` | Build workflow, VM test (with its scripts in `.github/test-vm/`), website |

## For a forking school

Edit the files in `config/`. In `config/school.env`, set `IMAGE` to
`ghcr.io/<your-account>/<your-repository>` in lower case; the workflow pushes there.
After the first build, make the package public on GitHub (package settings, "Change
visibility"), so that devices can pull it without logging in.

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
