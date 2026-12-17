# shellcheck shell=sh
# Goldfish OS: for the shared account schule, Files and the file dialogs
# label the home folder "Lokaler Ordner" ("Local folder") instead of
# "Persönlicher Ordner" ("Home"), to tell it apart from the network drives
# of "Meine Dateien".
#
# gettext's own mechanism: LANGUAGE names the language variant <lang>@goldfish
# first. Its catalogs (build/home-label, for nautilus, gtk40 and gtk30) hold
# only that label; for every other message gettext falls through to the next
# entry, the session's normal language. gnome-session (GNOME 51) starts
# through a login shell, so this file is read, and it passes the variable on
# to the session's services (D-Bus and systemd), including Files and the
# file dialog of the desktop portal. A session in a language without such a
# variant, and every other account, keep the system's labels.
if [ "$(id -un 2> /dev/null)" = schule ] && [ -z "${LANGUAGE:-}" ]; then
    goldfish_lang=${LANG%%[_.@]*}
    if [ -n "$goldfish_lang" ] && [ -d "/usr/share/locale/${goldfish_lang}@goldfish" ]; then
        export LANGUAGE="${goldfish_lang}@goldfish:${LANG%%.*}"
    fi
    unset goldfish_lang
fi
