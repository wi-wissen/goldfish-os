# Apps for the tablets (Guppy) from the school network

*Draft for the maintainer. Guppy is "Goldfish for Android tablets" (`wi-wissen/guppy`).
Nothing here runs or shows at a school without a cache or without tablets.*

## What and why

A room full of tablets should not load every app from the internet. The school server
feature already has a role for that, **Updates zwischenspeichern** (cache). It gets the
tablets' apps too. Two things are added to the **Schulserver** role: it hands out
`android.json` (apps and kiosk) for the whole school, and APKs the school
uploads itself. Another store (Aptoide, an own F-Droid repository) would add a client,
accounts and a second list of apps, and solve none of this.

## Addresses

| Port | Request | Answer |
| --- | --- | --- |
| 47111, cache | `GET /android/ID` | the file or answer of one allowed address; ID is the SHA-256 of that address. Range, ETag and If-None-Match work; a small part of a file that is not kept is loaded alone, because a tablet reads the table of contents of builds for other processors. 404: not allowed or not known. 503 with `Retry-After`: the cache is loading it, ask again. 502: the publisher did not answer |
| 47110, server | `GET /v1/settings` | as before; `files` also holds `android`. Laptops ignore the topic, as they ignore every topic they do not know |
| 47110, server | `GET /v1/android/apps` | the uploaded apps: package, version, size, SHA-256 (paired devices) |
| 47110, server | `GET /v1/android/apps/PACKAGE.apk` | the uploaded file, with Range and ETag (paired devices) |
| 47110, server | `GET /v1/android/sources` | what a cache may load: package names of F-Droid, fixed addresses, and projects at GitHub with the names of their files (caches the admin approved only) |

A cache asks for the sources every 10 minutes, and at once when a tablet asks for an ID it
does not know, so that an app added just now is not loaded thirty times.

A tablet finds the caches as a laptop does: `/v1/caches` from its school server, then
`/v1/cache` for the certificate of port 47111. Its own room comes first. Nothing in the
existing answers changes its meaning, so old devices and old servers go on as before.

## Configuration

`android.json` keeps the format Guppy has (`apps`, `kiosk`, `web_apps`, `add`, `remove`, `extra`, `home`, `app_sets`, ...). The app *Schulserver*
gets a page **Tablets**: the file, one for the whole school as with every other setting, and
the own APKs. The server checks the file like Guppy does before it keeps it
(`/var/lib/goldfish-server/android.json`, root only, part of the backup). The admin password,
keys and Wi-Fi are distributed exactly as today.

A file without `apps`, or none at all, means the standard list of Guppy: fourteen apps, changed by `add` and `remove`. `extra` puts
Honeydew (`music-studio`, 800 MB) on top of it; the page offers it switched off, and the cache loads it only if the file names
it. The server knows the same lists (`STANDARD_APPS` and `EXTRA_APPS` in `goldfish_android.py`), so the cache may load them like
the others. An APK uploaded on the page goes into `apps` where the file has it, else into `add`.

**Search for free apps.** The page finds apps of F-Droid by name or purpose and puts them into the same list, with their
signer. F-Droid's own index has 80 MB, so the page loads the small list Guppy's website makes out of it
(`apps/fdroid.json` next to `GUPPY_UPDATES`; `goldfish_free_apps.py`). The app loads it, not the root helper, and only when
somebody searches; the words typed stay on the server. If the school has no `android.json` yet, the page asks first,
because the new list takes the place of the apps the tablets got at their setup.

## What is kept, and how long

| What | Asked again | Deleted |
| --- | --- | --- |
| F-Droid's answer about an app, Guppy's `stable.json` and `testing.json` | after 10 minutes | when no `android.json` names the app any more |
| where the newest release of a project at GitHub lies | when a tablet asks for a file that is not known, at most once a minute | when no `android.json` names the app any more |
| an APK of F-Droid, of Guppy or of a release at GitHub | never (its address names the version) | one day after the publisher suggests another version |
| an APK from a fixed address | after 10 minutes, with its ETag; without ETag and date once a day | replaced by the next version |

If the publisher cannot be reached, the kept copy is served, whatever its age. An APK has
at most 1 GiB. The apps share the disk limit of the cache (half the disk) with the other
data; what was not used for the longest time goes first.

## Security

- **No open proxy.** A device cannot name an address, only the SHA-256 of one. The cache
  knows only the addresses it derives itself: F-Droid's answer and files for the listed
  packages, the fixed addresses, the files of the newest release of a project the standard
  list names, and Guppy's own updates. Redirects (GitHub Releases) are
  followed by the cache; every step must be `https` and a public host.
- **One download.** All requests for the same file wait for one download. At most four run
  at once.
- **The tablet does not trust the cache.** It checks package name, signer and, for Guppy,
  that the signer is the installed one, as with a direct download. If the cache is silent
  or anything is wrong, it loads from the internet. An F-Droid app without `signer` in
  `android.json` that is not installed yet has nothing to be checked against: there the
  tablet compares signer and signature block with those it reads from f-droid.org itself, so
  the first installation needs the internet. The page *Tablets* names these apps.
- **What a manipulated cache could still do:** hide a new version for a while. It cannot
  install anything, and it cannot go back to an older version of an installed app.
- **Uploads** only by an admin of the school server (the page asks for the admin
  password). Package name and signer are read from the APK and must match an entry
  `"source": "server"`; a damaged file or an older version is refused. An app in several
  parts is uploaded as the one file it comes in (`.apks`, `.xapk`, `.apkm`): every part is
  checked, all must be of the same app, version and signer, and the file is kept as it is.
  Each tablet chooses the parts for its processor, screen and language. An app with extra
  files (OBB) is refused with the reason, because Guppy cannot put them in place, and so is
  an older, encrypted `.apkm`. The page says that the school needs the publisher's permission
  to distribute an app.
- **Secrets:** a fixed address may hold one in its query. Addresses are therefore never
  logged and never appear in a request to the cache; logs name the host only.

## The versions of a tablet

On Goldfish OS the apps and the system are one image with one version. On a tablet the app Guppy
and Android are updated apart, so the page *Geräte* shows both, each with its state, in the column
*Version*. For this a tablet may add to its report (`POST /v1/report`) beside `image_version`
(`Guppy 0.3.0`):

| Field | Value |
| --- | --- |
| `image_state` | state of Guppy: `current`, `loading`, `waiting` |
| `android_version` | `14` |
| `android_patch` | the security patch level, `2026-11-05` |
| `android_state` | `current` (no update reported), `waiting`, `installing` (asked to install; Android tells nobody how far it is) |
| `android_waiting_since` | the day the update came, only while it waits or installs |
| `android_support_end` | the end of Google's security updates for this Android version, from endoflife.date (MIT licence); Guppy brings the list with it, no device asks that site |

All of them are optional, and a device whose `image_version` does not begin with `Guppy ` has none.
They come from the tablet, so the server keeps only what has exactly this form
(`goldfish_tablets.py`). An older server drops the fields; for an older tablet the page shows its one
version as before.

A mark in the cell says that the security updates for this version of Android have ended, or that the
patch level is older than 180 days. The sentence is in the details, which a click on the row opens.
*Update jetzt laden* goes for Guppy and for Android. The page asks first if a tablet is among the
devices, because it restarts by itself after an Android update.

## Tests

`server/tests/test_android.py` and `test_android_cache.py` need no VM: checks of the file,
APK reading, one download for many requests, Range, ETag, old versions, refused addresses,
and the real `nginx.conf` with the pinned nginx image. `server/tests/app-tablets.py` drives
the page *Tablets* and takes pictures. `test_tablets.py` and `app-devices.py` do the same for
the versions of a tablet on the page *Geräte*. `.github/workflows/test-android.yml` runs them in a
few minutes. The VM test, which is close to its time limit, is not made longer: it does not
show the tablets' apps behind the real containers with SELinux. In Guppy an emulator
(Android 11 and 16) runs against this code.
