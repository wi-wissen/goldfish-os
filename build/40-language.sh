#!/usr/bin/env bash
# Languages, keyboard and time zone from config/school.env (SPEC "Language").
#
#   LANGUAGES=de,en   the first entry is the system language, every further
#                     entry is installed and selectable in Settings
#   KEYMAP=de         keyboard layout, optionally with a variant: de, ch-fr,
#                     de-nodeadkeys (see build/keyboard.sh)
#   TIMEZONE=Europe/Berlin
#
# For each language the image gets Fedora's language packs (langpacks-<lang>,
# which pulls in the GNOME translations and fonts for it) and the hunspell
# spell-checking dictionary (hunspell-<lang>). Package names are derived from
# the language code, so a fork with LANGUAGES=fr,en needs no other change. The
# build fails if a language has no such packages.
#
# The shared account's AccountsService data is removed at every boot (see
# goldfish-reset-home), so its session always starts in the system language
# written here.
set -euo pipefail

school_env=/ctx/config/school.env

# Reads KEY from school.env, without running the file as shell code (the
# shared reader, see system/usr/libexec/goldfish/env-value).
school_value() {
    bash /ctx/system/usr/libexec/goldfish/env-value "$school_env" "$1"
}

fail() {
    echo "config/school.env: $*" >&2
    exit 1
}

languages=$(school_value LANGUAGES)
keymap=$(school_value KEYMAP)
timezone=$(school_value TIMEZONE)

IFS=, read -r -a langs <<< "${languages//[[:space:]]/}"
[ "${#langs[@]}" -gt 0 ] || fail "LANGUAGES is empty (example: LANGUAGES=de,en)."

# Package exists in the enabled repositories (or is installed already)?
package_exists() {
    [ -n "$(dnf5 -q repoquery --qf '%{name}\n' "$1" 2> /dev/null)" ]
}

packages=()
locales=()
for lang in "${langs[@]}"; do
    # A language code (de, fr) or a language with a territory (pt_BR).
    [[ "$lang" =~ ^[a-z]{2,3}(_[A-Z]{2})?$ ]] ||
        fail "'${lang}' in LANGUAGES is not a language code such as de, en or pt_BR."
    base=${lang%%_*}

    # The main locale of the language, for example de -> de_DE.UTF-8,
    # en -> en_US.UTF-8, pt_BR -> pt_BR.UTF-8 (langtable is Fedora's
    # language database, also used by the installer).
    locale=$(python3 -c '
import sys, langtable
lang, _, territory = sys.argv[1].partition("_")
found = langtable.list_locales(languageId=lang, territoryId=territory or None)
print(found[0] if found else "")
' "$lang")
    [ -n "$locale" ] || fail "no locale is known for the language '${lang}'."
    locales+=("$locale")

    # Language packs: langpacks-pt_BR exists for some languages, otherwise
    # langpacks-pt.
    if package_exists "langpacks-${lang}"; then
        packages+=("langpacks-${lang}")
    elif package_exists "langpacks-${base}"; then
        packages+=("langpacks-${base}")
    else
        fail "there are no language packs for '${lang}' (no package langpacks-${lang} or langpacks-${base})."
    fi

    # Spell-checking dictionary.
    if package_exists "hunspell-${base}"; then
        packages+=("hunspell-${base}")
    else
        fail "there is no spell-checking dictionary for '${lang}' (no package hunspell-${base})."
    fi

    # The locale itself. Silverblue ships all of glibc's locales
    # (glibc-all-langpacks); install the single one if that ever changes.
    if ! locale -a | grep -qix "${locale/.UTF-8/.utf8}"; then
        package_exists "glibc-langpack-${base}" ||
            fail "the locale ${locale} is missing and there is no package glibc-langpack-${base}."
        packages+=("glibc-langpack-${base}")
    fi
done

echo "Languages: ${langs[*]} (locales ${locales[*]})"
echo "Installing: ${packages[*]}"
dnf5 install -y "${packages[@]}"

# The label of the home folder for the shared account: "Lokaler Ordner"
# ("Local folder") instead of "Persönlicher Ordner" ("Home"), so that it is
# not mistaken for a network drive of "Meine Dateien". A language variant
# <lang>@goldfish whose catalogs hold only this label, for Files (nautilus,
# also the file dialog of the desktop portal) and GTK's file chooser (gtk40,
# gtk30); /etc/profile.d/goldfish-home-label.sh puts it first in LANGUAGE for
# schule, and gettext takes every other message from the normal catalogs.
# Each catalog is checked with glibc's gettext: the label comes from the
# variant, another message of the same domain still from the language.
for index in "${!langs[@]}"; do
    base=${langs[$index]%%_*}
    po=/ctx/build/home-label/${base}.po
    [ -f "$po" ] || continue
    dir=/usr/share/locale/${base}@goldfish/LC_MESSAGES
    install -d -m 0755 "$dir"
    domains=()
    for domain in nautilus gtk40 gtk30; do
        # GTK 3 only if the image has it (no host app of a pupil uses it
        # otherwise); Files and GTK 4 must be there.
        if [ "$domain" = gtk30 ] && [ "$base" != en ] && [ ! -f "/usr/share/locale/${base}/LC_MESSAGES/gtk30.mo" ]; then
            echo "home label: no gtk30 catalog for ${base}, skipped"
            continue
        fi
        python3 -I -B /ctx/build/home-label/msgfmt.py "$po" "${dir}/${domain}.mo"
        domains+=("$domain")
    done
    python3 -I - "${locales[$index]}" "$base" "$po" "${domains[@]}" <<'PYEOF'
import ast, ctypes, os, sys
locale_name, base, po = sys.argv[1:4]
domains = sys.argv[4:]
label = None
with open(po, encoding="utf-8") as f:
    lines = [l.strip() for l in f]
label = ast.literal_eval(lines[lines.index('msgid "Home"') + 1].split(" ", 1)[1])
# Another message of each domain, translated in the normal catalogs.
other = {"nautilus": "Trash", "gtk40": "_Cancel", "gtk30": "_Cancel"}
os.environ["LANG"] = locale_name
libc = ctypes.CDLL("libc.so.6")
libc.setlocale.restype = ctypes.c_char_p
libc.dgettext.restype = ctypes.c_char_p
def lookup(language, domain, msgid):
    if language:
        os.environ["LANGUAGE"] = language
    else:
        os.environ.pop("LANGUAGE", None)
    if not libc.setlocale(6, b""):
        sys.exit(f"home label: the locale {locale_name} is missing")
    return libc.dgettext(domain.encode(), msgid.encode()).decode()
variant = f"{base}@goldfish:{locale_name.split('.')[0]}"
for domain in domains:
    msgid = other[domain]
    got = lookup(variant, domain, "Home")
    if got != label:
        sys.exit(f"home label: {domain} gives {got!r} for Home with LANGUAGE={variant}, not {label!r}")
    plain, mixed = lookup(None, domain, msgid), lookup(variant, domain, msgid)
    if mixed != plain or (base != "en" and plain == msgid):
        sys.exit(f"home label: {domain} gives {mixed!r} for {msgid!r} with LANGUAGE={variant}, "
                 f"the language gives {plain!r}")
    print(f"home label: {domain}: Home -> {got!r}; {msgid!r} -> {mixed!r} from the {base} catalog")
PYEOF
done

# Firefox's language packs come with the Flatpak (org.mozilla.firefox.Locale,
# installed by Flatpak for the same languages); build/firefox-profile.sh
# fails if one is missing.

# System language: used by GDM, the shared account's session and all
# services, including Goldfish's own tools.
cat > /etc/locale.conf <<EOF
# Written by build/40-language.sh from LANGUAGES in config/school.env.
LANG=${locales[0]}
EOF

# Keyboard. KEYMAP is an XKB layout with an optional variant (graphical
# session); the text console gets the matching console keymap, or "us" if
# there is none (build/keyboard.sh).
keyboard=$(bash /ctx/build/keyboard.sh "$keymap")
{
    read -r xkb_layout
    read -r xkb_variant
    read -r console_keymap
} <<< "$keyboard"
# GNOME writes a layout with a variant as "layout+variant".
gnome_source=${xkb_layout}${xkb_variant:++${xkb_variant}}

# The same files systemd-localed (localectl) writes.
{
    echo "# Written by build/40-language.sh from KEYMAP in config/school.env."
    echo "KEYMAP=${console_keymap}"
    echo "XKBLAYOUT=${xkb_layout}"
    [ -z "$xkb_variant" ] || echo "XKBVARIANT=${xkb_variant}"
    echo "XKBMODEL=pc105"
} > /etc/vconsole.conf
install -d -m 0755 /etc/X11/xorg.conf.d
{
    echo "# Written by build/40-language.sh from KEYMAP in config/school.env."
    echo 'Section "InputClass"'
    echo '        Identifier "system-keyboard"'
    echo '        MatchIsKeyboard "on"'
    echo "        Option \"XkbLayout\" \"${xkb_layout}\""
    [ -z "$xkb_variant" ] || echo "        Option \"XkbVariant\" \"${xkb_variant}\""
    echo '        Option "XkbModel" "pc105"'
    echo 'EndSection'
} > /etc/X11/xorg.conf.d/00-keyboard.conf

# GNOME's input source for every account and the login screen. The dconf
# databases are compiled by build/50-desktop.sh.
for db in local gdm; do
    install -d -m 0755 "/etc/dconf/db/${db}.d"
    cat > "/etc/dconf/db/${db}.d/40-goldfish-keyboard" <<EOF
# Written by build/40-language.sh from KEYMAP in config/school.env.
[org/gnome/desktop/input-sources]
sources=[('xkb', '${gnome_source}')]
EOF
done

# Time zone.
[[ "$timezone" =~ ^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$ ]] && [ -f "/usr/share/zoneinfo/${timezone}" ] ||
    fail "TIMEZONE='${timezone}' is not a known time zone (example: Europe/Berlin)."
ln -sfn "../usr/share/zoneinfo/${timezone}" /etc/localtime

echo "System language ${locales[0]}, keyboard ${gnome_source} (console ${console_keymap}), time zone ${timezone}."

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
