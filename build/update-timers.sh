#!/usr/bin/env bash
# Writes the settings of the two update timers from config/school.env into
# systemd drop-ins below ROOT:
#
#   update-timers.sh SCHOOL_ENV ROOT
#
#   UPDATE_INTERVAL             goldfish-update.timer: OnUnitActiveSec=
#   UPDATE_RANDOM_DELAY         goldfish-update.timer: RandomizedDelaySec=
#   APPS_UPDATE_RANDOM_DELAY    goldfish-apps-update.timer: RandomizedDelaySec=
#
# Called by build/30-system.sh with ROOT=/ during the image build. The VM
# test calls it with another school.env and a scratch directory to check that
# a changed key changes the timers and that an invalid value fails the build.
# Why the timers use these settings is explained in the timer units
# (system/usr/lib/systemd/system/goldfish-*.timer).
set -euo pipefail

school_env=$1
root=$2
env_value="$(dirname "$0")/../system/usr/libexec/goldfish/env-value"

# Prints the value of KEY; fails the build if it is missing or no time span
# that systemd accepts.
timespan() { # key example
    local value
    value=$(bash "$env_value" "$school_env" "$1")
    if [ -z "$value" ]; then
        echo "$1 is not set in config/school.env (example: $2)." >&2
        return 1
    fi
    if ! systemd-analyze timespan "$value" > /dev/null 2>&1; then
        echo "$1='${value}' in config/school.env is not a valid time span (example: $2)." >&2
        return 1
    fi
    echo "$value"
}

interval=$(timespan UPDATE_INTERVAL 3h)
update_delay=$(timespan UPDATE_RANDOM_DELAY 30min)
apps_delay=$(timespan APPS_UPDATE_RANDOM_DELAY 30min)

install -d -m 0755 "${root}/usr/lib/systemd/system/goldfish-update.timer.d" \
    "${root}/usr/lib/systemd/system/goldfish-apps-update.timer.d"

cat > "${root}/usr/lib/systemd/system/goldfish-update.timer.d/10-school.conf" <<CONF
# Written by build/update-timers.sh from UPDATE_INTERVAL and
# UPDATE_RANDOM_DELAY in config/school.env.
[Timer]
OnUnitActiveSec=${interval}
RandomizedDelaySec=${update_delay}
CONF

cat > "${root}/usr/lib/systemd/system/goldfish-apps-update.timer.d/10-school.conf" <<CONF
# Written by build/update-timers.sh from APPS_UPDATE_RANDOM_DELAY in
# config/school.env.
[Timer]
RandomizedDelaySec=${apps_delay}
CONF

echo "goldfish-update.timer: every ${interval}, random delay up to ${update_delay}"
echo "goldfish-apps-update.timer: daily, random delay up to ${apps_delay}"
