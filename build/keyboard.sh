#!/usr/bin/env bash
# Works out the keyboard settings for KEYMAP from config/school.env. Called by
# build/40-language.sh.
#
#   keyboard.sh KEYMAP
#
# KEYMAP is an XKB keyboard layout, optionally with a variant after a hyphen:
# "de", "ch-fr" (Swiss French), "de-nodeadkeys", "us-intl". The names are
# those in /usr/share/X11/xkb/symbols/ (the layout is the file name, the
# variant one of its xkb_symbols sections); GNOME Settings lists them, too.
#
# Prints three lines: the XKB layout, the XKB variant (empty for the basic
# layout) and the keymap of the text console. The console keymap is found
# the way localectl does it: a keymap converted from XKB with the same name
# ("ch-fr"), otherwise the matching line of systemd's kbd-model-map,
# otherwise one for the layout without the variant. If there is none, the
# console falls back to "us" with a warning; the graphical desktop is not
# affected. An unknown layout or variant fails.
set -euo pipefail

keymap=$1
fail() {
    echo "config/school.env: $*" >&2
    exit 1
}

# A layout name has no hyphen; everything after the first one is the variant.
layout=${keymap%%-*}
variant=""
[ "$layout" = "$keymap" ] || variant=${keymap#*-}

if ! [[ "$layout" =~ ^[a-z]{2,8}$ ]] || [ ! -f "/usr/share/X11/xkb/symbols/${layout}" ]; then
    fail "KEYMAP='${keymap}': '${layout}' is not a keyboard layout (examples: de, fr, ch-fr, us-intl)."
fi
if [ -n "$variant" ]; then
    if ! [[ "$variant" =~ ^[A-Za-z0-9_-]+$ ]] ||
        ! grep -q "^[[:space:]]*xkb_symbols[[:space:]]*\"${variant}\"" "/usr/share/X11/xkb/symbols/${layout}"; then
        fail "KEYMAP='${keymap}': '${variant}' is not a variant of the layout '${layout}'."
    fi
fi

# The text console's keymap.
console=""
converted=${layout}${variant:+-${variant}}
if compgen -G "/usr/lib/kbd/keymaps/xkb/${converted}.map*" > /dev/null; then
    console=$converted
else
    # kbd-model-map: console keymap, XKB layout, model, variant, options.
    console=$(awk -v layout="$layout" -v variant="${variant:--}" '
        !/^#/ && $2 == layout && $4 == variant { print $1; exit }
    ' /usr/share/systemd/kbd-model-map)
fi
if [ -z "$console" ] && [ -n "$variant" ]; then
    if compgen -G "/usr/lib/kbd/keymaps/xkb/${layout}.map*" > /dev/null; then
        console=$layout
    else
        console=$(awk -v layout="$layout" '!/^#/ && $2 == layout && $4 == "-" { print $1; exit }' \
            /usr/share/systemd/kbd-model-map)
    fi
    [ -z "$console" ] || echo "Warning: the text console uses the keymap '${console}' without the variant '${variant}'." >&2
fi
if [ -z "$console" ]; then
    echo "Warning: there is no console keymap for '${keymap}'; the text console uses 'us'." >&2
    console=us
fi

printf '%s\n%s\n%s\n' "$layout" "$variant" "$console"
