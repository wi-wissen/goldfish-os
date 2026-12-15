#!/usr/bin/env bash
# Writes the pointer speeds of the shared account from config/school.env into
# a dconf default of its database (schule.d) below ROOT:
#
#   pointer-speed.sh SCHOOL_ENV ROOT
#
#   TOUCHPAD_SPEED   org.gnome.desktop.peripherals.touchpad speed
#   MOUSE_SPEED      org.gnome.desktop.peripherals.mouse speed
#
# Both are optional: GNOME's speed from -1.0 (slowest) to 1.0 (fastest);
# empty or missing keeps GNOME's default (0). Defaults only, not locked. An
# invalid value fails the build. Called by build/50-desktop.sh with ROOT=/
# before the dconf databases are compiled; the VM test calls it on a device
# with another school.env to check that a value arrives in schule's session.
set -euo pipefail

school_env=$1
root=$2
env_value="$(dirname "$0")/../system/usr/libexec/goldfish/env-value"
[ -f "$env_value" ] || env_value=/usr/libexec/goldfish/env-value
file=$root/etc/dconf/db/schule.d/50-goldfish-pointer

settings=""
for setting in TOUCHPAD_SPEED:touchpad MOUSE_SPEED:mouse; do
    key=${setting%%:*}
    device=${setting#*:}
    value=$(bash "$env_value" "$school_env" "$key")
    [ -n "$value" ] || continue
    if ! [[ $value =~ ^-?[0-9]+(\.[0-9]+)?$ ]] ||
        ! python3 -c 'import sys; sys.exit(not -1 <= float(sys.argv[1]) <= 1)' "$value"; then
        echo "${key}='${value}' in config/school.env is not a number from -1.0 to 1.0 (example: 0.3)." >&2
        exit 1
    fi
    settings+=$'\n'"[org/gnome/desktop/peripherals/${device}]"$'\n'"speed=${value}"$'\n'
done

rm -f "$file"
if [ -n "$settings" ]; then
    install -d -m 0755 "$(dirname "$file")"
    printf '%s\n%s' "# Written by build/pointer-speed.sh from TOUCHPAD_SPEED and MOUSE_SPEED in config/school.env." \
        "$settings" > "$file"
    cat "$file"
fi
