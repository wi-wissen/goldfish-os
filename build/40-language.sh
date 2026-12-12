#!/usr/bin/env bash
# Languages, keyboard and time zone from config/school.env (SPEC "Language").
#
#   LANGUAGES=de,en   the first entry is the system language, every further
#                     entry is installed and selectable in Settings
#   KEYMAP=de         keyboard layout (an XKB layout name)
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

# Firefox (RPM in the base image) carries its translations in
# firefox-langpacks; English (en-US) is built in.
for lang in "${langs[@]}"; do
    base=${lang%%_*}
    [ "$base" = en ] && continue
    if ! compgen -G "/usr/lib64/firefox/langpacks/langpack-${base}*@firefox.mozilla.org.xpi" > /dev/null; then
        fail "Firefox has no language pack for '${lang}' in /usr/lib64/firefox/langpacks."
    fi
done

# System language: used by GDM, the shared account's session and all
# services, including Goldfish's own tools.
cat > /etc/locale.conf <<EOF
# Written by build/40-language.sh from LANGUAGES in config/school.env.
LANG=${locales[0]}
EOF

# Keyboard. KEYMAP is an XKB layout (graphical session); the text console
# uses the console keymap that systemd's table maps to the same layout.
[[ "$keymap" =~ ^[a-z]{2,8}$ ]] || fail "KEYMAP='${keymap}' is not a keyboard layout such as de, fr or us."
[ -e "/usr/share/X11/xkb/symbols/${keymap}" ] || fail "KEYMAP='${keymap}' is not a known keyboard layout."
console_keymap=$(awk -v layout="$keymap" '
    !/^#/ && $1 == layout && $2 == layout && $4 == "-" { print $1; exit }
' /usr/share/systemd/kbd-model-map)
if [ -z "$console_keymap" ]; then
    console_keymap=$(awk -v layout="$keymap" '!/^#/ && $2 == layout && $4 == "-" { print $1; exit }' /usr/share/systemd/kbd-model-map)
fi
[ -n "$console_keymap" ] || fail "there is no console keymap for the keyboard layout '${keymap}'."

# The same files systemd-localed (localectl) writes.
cat > /etc/vconsole.conf <<EOF
# Written by build/40-language.sh from KEYMAP in config/school.env.
KEYMAP=${console_keymap}
XKBLAYOUT=${keymap}
XKBMODEL=pc105
EOF
install -d -m 0755 /etc/X11/xorg.conf.d
cat > /etc/X11/xorg.conf.d/00-keyboard.conf <<EOF
# Written by build/40-language.sh from KEYMAP in config/school.env.
Section "InputClass"
        Identifier "system-keyboard"
        MatchIsKeyboard "on"
        Option "XkbLayout" "${keymap}"
        Option "XkbModel" "pc105"
EndSection
EOF

# GNOME's input source for the shared account and the login screen. The
# dconf databases are compiled by build/50-desktop.sh.
for db in local gdm; do
    install -d -m 0755 "/etc/dconf/db/${db}.d"
    cat > "/etc/dconf/db/${db}.d/40-goldfish-keyboard" <<EOF
# Written by build/40-language.sh from KEYMAP in config/school.env.
[org/gnome/desktop/input-sources]
sources=[('xkb', '${keymap}')]
EOF
done

# Time zone.
[[ "$timezone" =~ ^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$ ]] && [ -f "/usr/share/zoneinfo/${timezone}" ] ||
    fail "TIMEZONE='${timezone}' is not a known time zone (example: Europe/Berlin)."
ln -sfn "../usr/share/zoneinfo/${timezone}" /etc/localtime

echo "System language ${locales[0]}, keyboard ${keymap} (console ${console_keymap}), time zone ${timezone}."

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
