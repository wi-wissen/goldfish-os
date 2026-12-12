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
[`build-image`](.github/workflows/build-image.yml) on `main` builds and publishes a new
image. Pushes that only change the website (`site/`), the documentation (`docs/`) or
this README do not create a new image version. A manual run on another branch only builds and checks the image. Its version has
the form `YYYY.MM.DD.N` (UTC date, `N` counts the builds of that day). The version, the
build date and the Git commit are recorded

- in `/usr/lib/os-release` as `IMAGE_VERSION`, `GOLDFISH_VERSION`,
  `GOLDFISH_BUILD_DATE` and `GOLDFISH_GIT_COMMIT`, and
- in the image labels `org.opencontainers.image.version`, `.created` and `.revision`.

## How a device works

| What | Where |
| --- | --- |
| Shared account `schule`: logs in automatically, no password, no sudo | `system/usr/lib/sysusers.d/goldfish.conf`, `system/etc/gdm/custom.conf` |
| Its home is deleted and rebuilt from `config/home-template/` at every boot | `goldfish-reset-home.service` |
| Account `admin` (member of `wheel`), device name, Wi-Fi, Firefox bookmarks | `goldfish-apply-setup`, run once at the first boot with the installer's `goldfish.env`, and by the admin tool *Device setup* |
| Updates: two minutes after boot and every `UPDATE_INTERVAL`, `bootc upgrade` stages a newer image; it becomes active at the next restart, the device never restarts by itself | `goldfish-update.timer`, `goldfish-update.service`; admin tool *Update now* |
| Device name, running version, last update check, waiting update | *Device Info* (`goldfish-device-info`, also `--text` and `--json`) |

Units, scripts and tools are in `system/`, which mirrors the file system of the image
(`system/usr/bin/x` becomes `/usr/bin/x`). Device state lives in `/etc` and `/var` and
survives updates: `/etc/hostname`, the admin account, the NetworkManager connection
`goldfish-wifi`, `/etc/goldfish/device.env` (non-secret settings),
`/etc/firefox/policies/policies.json` and `/var/lib/goldfish/update-state.json`.

The workflow [`test-vm`](.github/workflows/test-vm.yml) installs every pushed image in a
virtual machine and checks this behaviour; its screenshots are attached to the run.

## Repository layout

| Path | Content |
| --- | --- |
| `Containerfile` | Starts from `quay.io/fedora/fedora-silverblue:45`, runs the build steps, then `bootc container lint --fatal-warnings` |
| `build/` | Build steps, run in order by `build/build.sh` |
| `config/` | Everything a school changes: `school.env`, `packages.list`, `flatpaks.list`, wallpaper, `home-template/` |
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
