# German nouns for first passwords

`nouns-de.txt` is the word list the school server draws first passwords from: one
capitalised German noun per line, 4 to 8 letters, no umlauts or ß.

## Source

- Project: [dys2p/wordlists-de](https://github.com/dys2p/wordlists-de)
- File: `de-2048-v1.txt`, commit `6ef31b9aefb8735a7b066592393d12843ec502cd`
- Licence: the project offers the lists under the Unlicense, CC0 1.0 or BSD-3-Clause, at
  the user's choice. Goldfish OS uses them under
  [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/), which is compatible with
  GPL-3.0-or-later.

## Changes

- Kept only the nouns. To tell nouns apart, the German Hunspell dictionary igerman98
  (`de_DE`, from [wooorm/dictionaries](https://github.com/wooorm/dictionaries)) was used
  as a classifier at the time the list was made; no part of that dictionary is shipped.
- Removed words that are unsuitable for children or easily misread, and words longer
  than 8 or shorter than 4 letters.
- Capitalised every word.

The resulting list (1317 words) is part of Goldfish OS and may be used under CC0 1.0 as
well.
