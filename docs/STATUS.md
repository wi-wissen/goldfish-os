# Status and working agreements

Read this after `CLAUDE.md` and before `docs/SPEC.md` when you pick the project up in a
new session. It says where the project stands and how the maintainer wants the work done.
Keep it short and current: update it when a milestone lands or an agreement changes.

## Where the project stands (24 December 2026)

- All stages of the specification are implemented, including the later scope additions:
  network drives, Classroom (version 3), the school server with caches, teacher
  permission and the import from beste.schule (version 4), TPM-sealed secrets, the two
  desktop layouts, the app *Darstellung* and the website.
- Released: **v3.0** (stable, image `2026.12.22.1`). The maintainer declared this state
  feature complete. It has passed every VM test; it has **not** been tested on real
  hardware as a whole. The maintainer last tested images on real computers on
  18 December 2026 and has not started an installer stick since about 15 December.
- After v3.0: the switch *Webfilter* in *Klassenraum* (see `docs/SPEC.md`, "Version 3
  feature"), with the Firefox extension from the repository `wi-wissen/classroom-webfilter`.
  The lists of its categories and its releases live there. Not in a stable release yet.
- Also after v3.0: Marmota Office (the maintainer's own project, from FlatPark) replaces
  LibreOffice. Not in a stable release yet.
- Also after v3.0: Android tablets of the project Guppy (`wi-wissen/guppy`) in *Klassenraum*
  and on the page *Tablets* of the app *Schulserver* (`docs/ANDROID-APPS.md`). A technical
  preview: tested in emulators only, never on a real tablet. The start page of the website announces it in a
  plain tile with Guppy's logo below the download, without pictures of it.
- Also after v3.0: the switch *Für einen neuen Tag neu starten* (`daily_restart`, off by
  default, set for the school on the school server and per device): the device does not go on with the session of an earlier day (README, "The day
  of the session"). Not tested on a real laptop; this must happen before a stable
  release (`docs/SPEC.md`, "At school").
- Also after v3.0: the shared account is called `guest` (before: `schule`); its name on the
  screen is `account_name` in `desktop.json`. Installed devices rename it at the first start.
  Not run in a VM yet.
- The shared account is also reset when it signs out, with OverlayFS and without a restart
  (31 December 2026); on request it keeps forgotten files for a while (`keep_files`, off by
  default). Proven in a container (`.github/test-reset/container-test.sh`, run it
  after every change to the reset); the VM test `reset-only.sh` (SELinux, GDM, Firefox and
  the Flatpak apps on the layer) has not run yet.
- *Nur freigegebene Drucker* (`only_released_printers` in `rooms.json`, off by default;
  switch, search and rooms on the school server's page *Räume*, 31 December 2026): network
  printers that nobody released are kept out of Avahi and so out of print dialogs. Proven
  with two containers (`.github/test-printers/container-test.sh`), without IPv6; the VM
  test (check 27, SELinux) has not run yet, and no real printer was searched for.
- Restricted services (`docs/SPEC.md`, 31 December 2026): proven in a container with
  Samba, zot and nginx (`.github/test-services/container-test.sh`, run it after every
  change to these units); with SELinux and a TPM not yet (VM tests
  `server-accounts-only.sh`, `server-cache-test.sh`, `server-s5-only.sh`,
  `secrets-test.sh`, `classroom-test.sh`).
- Also after v3.0 (31 December 2026): signed images that the devices require, no unnoticed
  way back to an older version, caches that need the admin's approval, Samba, nginx and
  zot renewed by every image build, and a weekly build for *Test*. Checked by logic tests
  only; no VM test and no image build has run with them yet. The first build needs the
  signing keys (`config/signing/README.md`). Versions from before the signature are refused
  by devices that have this one, so a stable release should follow soon.
- Website: https://goldfish-os.de (GitHub Pages, `site/`).

## Releases and channels

The rule is in the README ("Update channels") and in `docs/SPEC.md` ("Updates and
versions"). In short:

- Every image build gets a version such as `2026.12.22.1`. `:testing` follows every
  build that passed the VM tests.
- A release tag with `-alpha`, `-beta` or `-rc` is a pre-release: its sticks hold the
  image of `:testing`, and devices installed from it follow the channel *Test*. The
  assistant may publish these.
- A release tag without suffix is stable: started by hand on `main` in *Build installer
  stick* with the release tag and the tested image version. It moves `:stable` and
  `:latest`. **Only the maintainer decides a stable release;** never start one unasked.
- Git tags cannot be pushed from the assistant's environment. The workflow creates the
  tag with the release; the assistant starts it with a `workflow_dispatch` call.

## Open points (nothing here is in progress)

- Tests on real hardware: `docs/TESTING-HARDWARE.md`. The maintainer does them.
- Undecided by the maintainer: an AirPlay receiver (UxPlay), a request to upstream GNOME,
  an English version of the app *Schulserver*, the limit of 2 Mbit/s for *Bildschirm
  zeigen* (to be judged after the hardware test).
- Known and small: the wallpaper crop with two monitors; the app *Schulserver* clears a
  wallpaper without telling the device at once.
- Known and rare: GNOME Shell can crash (signal 11) while the session ends at a restart,
  about 0.3 s after "Shutting down GNOME Shell". Seen once, on 24 December 2026, in
  attempt 2 of run 51418154215; attempt 3 with the same image passed. The desktop was
  already closing and the device started normally. Just before it, ArcMenu
  (`theming.js`) and Dash to Panel (`panel.js`) access objects that are already gone;
  that they cause the crash is not proven (no core dump). `check_shell_crash` stays
  strict. If it happens again, look there first.
- Decided not to do: DNS servers in `network.json` and a list for the protection of
  minors (23 Dec 2026): schools filter in their own network.
- Decided not to do: retrying the power notice right after the desktop starts (branch
  `claude/power-notice-retry` was left unmerged on purpose).
- Old `claude/*` branches can all be deleted. The assistant's environment cannot delete
  branches; the maintainer does it.

## How the maintainer wants the work done

- Answer in German, short and concrete, in plain language for a person. Write results
  yourself; no long agent reports, no estimates of programming time.
- Work autonomously and decide technical questions yourself. Delegate larger work to
  subagents and supervise them; give them hard limits (branch, number of workflow runs,
  what they must not touch). Start fresh agents; use the stronger model for hard tasks
  and the cheaper one for simple ones. Ask before anything that costs noticeably.
- Finish things. Do not report something as planned for later; if something cannot be
  done cleanly, say so early instead of building a workaround. Prefer the standard
  mechanism of the platform over an individual construction.
- Not in scope: users who hack their way around the system, and edge cases that last a
  second. Do not build for them and do not document them.
- Nothing is rolled out widely yet: no update path or backward compatibility is needed
  for features that have not been in a stable release.
- Wording in German interfaces and pages: gender with a colon (*Schüler:innen*,
  *Lehrer:innen*, *Jede:r*); *Lehrerrechner* stays. Name no persons. Short hints in the
  interface are welcome, chatter is not. Table texts stay short.
- For anything visual, look at the existing pages first and keep their wording, colours
  and fonts. Send screenshots in the chat when something visible is finished.
- The website documentation grows with every feature, in the same change.

## Procedure for changes

- Iterate with the fast tests (`test-server.yml`, the stick's logic test, local checks);
  a push starts only those its files need. A full image build with all tests is the final
  proof only.
- Collect finished branches on `claude/next` and prove them with one full run before
  they go to `main`: *Build image* started by hand on that branch builds, tests everything
  and publishes nothing. If a part fails, run only that part again (*Test in VM*, "only",
  or a script of *Test school server (fast)*). A push to `main` that touches the image, `build/` or
  `build-image.yml` starts an image build and replaces a waiting one, so bundle such
  pushes.
- Before a push that touches the site: `python3 build/site-docs.py --check`,
  `build/check-site-links.py`, `build/check-config-docs.py`,
  `build/check-config-editor.py`, `node build/check-site-editor.js`.
- A failed *Deploy site* cannot be repaired with "re-run failed jobs" (duplicate Pages
  artifact); start the workflow again instead.

## Security principles the maintainer stated

- Everything works without a school server; the main password (`root`) always gets in. The
  admin password opens only what belongs to teaching (SPEC, accounts).
- A school server switches devices on and off only inside its own network, never
  remotely. A school's admin may see pupils' files, not teachers'. The school authority
  sees disk usage only, never files.
- The school key must never be readable by the account `guest`. A pupil device holds it
  only encrypted with the admin password; the usable key is on teacher PCs and the
  school server. That a removed disk reveals the Wi-Fi password is accepted; with a TPM, a controlled boot order
  and a kept admin password the system counts as secure. Data on the school server stay
  unencrypted (it stands in a server room).
- Settings a user can write, such as `.goldfish.json`, are hostile input: validate
  everything, accept no paths or links to files elsewhere.
