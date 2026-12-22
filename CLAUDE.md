# Goldfish OS

This repository builds Goldfish OS, a Linux image for school computers that resets the
user session at every boot. The full specification is `docs/SPEC.md`. Read it completely
before doing anything else; it is the source of truth for scope and behaviour.

## How to work in this repository

- Implement the specification stage by stage, in the order of its section
  "Implementation stages". Start with stage 1.
- A stage is finished only when its "Done when" check passes. Show the maintainer the
  evidence (workflow run, VM test output, screenshots) before starting the next stage.
- Where the specification names a technique, package or ID, verify it against current
  upstream documentation before building on it. If something does not work as specified,
  stop, report what you found, and propose an alternative. Do not silently change scope.
- Never commit secrets. Wi-Fi and admin passwords live only on the installer stick.
- Everything a forking school changes belongs in `config/`. Keep the rest generic.
- Repository, code comments, README and commit messages are in English.
  The maintainer writes German; answer him in German, short and concrete.
- Commit in small steps with clear messages and push to `main`.

## What is already here

- `docs/SPEC.md`: the specification.
- `docs/STATUS.md`: where the project stands, what is open, and how the maintainer wants
  the work done. Read it first in a new session; all stages are implemented.
- `branding/`: the logo (colour, dark, single colour, horizontal lockup, favicons).
  Colours: orange #F5821F, amber #FFB000, navy #1B2B4B, light #F2F4F8.

## Supplied by the maintainer during the work

- The default wallpaper for `config/` and its credit line. Until it arrives, use a plain
  navy placeholder and say so.

## Things the maintainer decides, not you

- Anything listed under "Not part of version 1" in the specification stays out.
- Changes to the app list, the licence (GPL-3.0-or-later) or the project name.
