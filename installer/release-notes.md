Goldfish OS is a Linux system for shared school computers: one shared account logs in by itself, and everything a user did is gone after a restart. This release holds the installer sticks. Installed devices update themselves from the container registry.

## Image on the sticks

| | |
| --- | --- |
| Image | `@IMAGE@:@VERSION@` |
| Digest | `@DIGEST@` |

@CHANNEL@ They download newer versions by themselves, so the version on the stick only decides what is installed first. `updates` in `device.json` or *Device setup* chooses another channel; a device paired with a school server follows the server's channel.

## Files

Download either the network stick or all parts of the full stick, plus `SHA256SUMS`.

@FILES@

- **Network stick** (`goldfish-netinstaller-@VERSION@.img.xz`): the installer only. Installs over the network, by cable or with the Wi-Fi from `network.json`. USB stick of 2 GB or more.
- **Full stick** (`goldfish-installer-@VERSION@.img.xz.001`, `.002`, ...): the installer and the image. Installs without a network. Join the parts first (Windows: `copy /b goldfish-installer-@VERSION@.img.xz.001 + goldfish-installer-@VERSION@.img.xz.002 goldfish-installer-@VERSION@.img.xz`, or open the `.001` file with 7-Zip; Linux and macOS: `cat goldfish-installer-@VERSION@.img.xz.0* > goldfish-installer-@VERSION@.img.xz`). USB stick of 8 GB or more.
- `SHA256SUMS`: checksums of every file, of the parts and of the joined file. Check with `sha256sum -c --ignore-missing SHA256SUMS` (Linux), or compare the output of `shasum -a 256 <file>` (macOS) or `certutil -hashfile <file> SHA256` (Windows) with the file's line in `SHA256SUMS`.
- `SHA256SUMS.sig`: the project's signature of `SHA256SUMS`. To check that the sticks come from this project, download [`main.pub`](@REPO_URL@/blob/main/config/signing/main.pub) and run `openssl dgst -sha256 -verify main.pub -signature SHA256SUMS.sig SHA256SUMS`; it must answer `Verified OK`.

Write the `.img.xz` file to a USB stick with Rufus (DD mode), balenaEtcher or Fedora Media Writer, then copy the configuration files you need from the folder `examples` to the top level of the stick's drive `GOLDFISH` and edit them (every file and key: https://goldfish-os.de/config/). **The installation erases the internal disk of the computer.**

Devices installed with an earlier stick convert their settings to the configuration files by themselves at the first boot of this version.

## Licence

From version 2 on, Goldfish OS is licensed under the GNU General Public License, version 3 or any later version (GPL-3.0-or-later). Releases up to v1.0-rc6 were published under the Apache License 2.0 and stay so.

## Installation guide

- Step by step with screenshots: https://goldfish-os.de/install/
- The configuration files: https://goldfish-os.de/config/
- README with the full install guide, daily use, admin tasks and troubleshooting: @REPO_URL@#readme

## Tested and not tested

@TESTED@ (QEMU with UEFI firmware, in GitHub Actions): the build of both sticks, an unattended installation from the full stick, an installation over the network with the stick pulled after the questions, the refusal of a forced installation from the network stick and of configuration files that cannot be used, and the installed system itself (reset at boot, updates, apps, desktop).

Not tested yet, on real hardware:

- Writing the sticks on Windows with Rufus and balenaEtcher
- The `GOLDFISH` drive appearing on Windows after writing, and editing the configuration files there
- An installation over real Wi-Fi
- Secure Boot on real firmware
- Installing to an eMMC disk
- Laptop lid behaviour (on the charger and on battery)
- Printers and projectors (HDMI, Network Displays)
