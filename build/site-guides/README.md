# Guides with pictures

One file per page of the website's guides (the school server, `site/server/` and
`site/de/server/`; with `group` the classroom management, `site/classroom/…`). `build/site-docs.py` writes the pages from them, with the layout of
the installation guide: a step is a picture and one or two short sentences.

Each file defines `PAGE`, a dictionary. Every text is a pair `(German, English)` of HTML.

| Key | Content |
| --- | --- |
| `path` | the page's path on the site, for example `server/cache/` |
| `group` | optional: `"classroom"` puts the page into the navigation's group *In the classroom*, `"install"` into *Installation*, instead of *School server* |
| `images` | optional: the folder of its pictures under `site/`, for example `img/classroom/` (default `img/server/`) |
| `order` | its place in the navigation and in the overview |
| `nav`, `summary` | its name in the navigation and one sentence for the overview page |
| `title`, `description`, `h1`, `lead` | the page's head |
| `sections` | a list of parts, each with `id`, `heading`, optionally `eyebrow`, `intro`, `steps`, `cards`, `table` (`head`: the columns' names, `rows`: lists of cells, each a pair or plain HTML), `facts` (one-line texts, a list), `callout`, `note`, `pages` (the cards of all other guides) |

A step has `id`, `title`, `text`, optionally `tag` and `shots`. A card has `title`, `text`
and optionally `shots`. A shot has `img` (the files `site/img/server/IMG-WIDTH.webp`),
`alt`, `caption`, optionally `narrow`, and for `build/site-shots.py` `src` (the name of the
screenshot in a VM test's folder `site-shots/`) and `crop`.

In texts `{home}` is the start page in the page's language, `{server}` the overview of
the school server, `{classroom}` the page of the classroom management, `{site}` the site's root and `{lang}` the language.

A new page is a new file here; the navigation and the overview follow. Pictures come
from the VM tests (`site_shot` in `.github/test-vm/server-site-shots.sh`), never from a
real school, and show invented names only.
