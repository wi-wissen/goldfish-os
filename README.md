# Goldfish OS

Goldfish OS is a Linux system for shared school computers that forgets everything a
user did as soon as the machine restarts. It is a bootable container image (bootc)
based on Fedora Silverblue with GNOME, built by GitHub Actions and published on the
GitHub Container Registry.

The full specification is [docs/SPEC.md](docs/SPEC.md).

> **Status:** early development. The build pipeline is in place; the image is still
> plain Fedora Silverblue 45 with version information added. Accounts, the reset at
> boot, the desktop, the apps and the installer stick follow in later stages. Do not
> install it on school computers yet.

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

## Repository layout

| Path | Content |
| --- | --- |
| `Containerfile` | Starts from `quay.io/fedora/fedora-silverblue:45`, runs the build steps, then `bootc container lint --fatal-warnings` |
| `build/` | Build steps, run in order by `build/build.sh` |
| `config/` | Everything a school changes: `school.env`, `packages.list`, `flatpaks.list`, wallpaper |
| `branding/` | Logo files |
| `docs/SPEC.md` | Specification |
| `.github/workflows/` | Build workflow |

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
