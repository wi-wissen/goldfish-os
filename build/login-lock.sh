#!/usr/bin/env bash
# The login screen refuses the shared account guest while
# /run/goldfish/guest-locked exists, and shows the text in it: from the
# sign-in on, until the home has been reset after the sign-out (see
# goldfish-reset-home). Called by build/30-system.sh.
#
# pam_nologin does this for the whole system with /run/nologin; here it gets
# a file of its own and is skipped for every other account. The lines go in
# front of the account section of the two PAM services with which GDM signs
# people in: on the login screen and automatically.
#
#   login-lock.sh [DIRECTORY]     (default /usr/lib/pam.d)
set -euo pipefail

directory=${1:-/usr/lib/pam.d}
for service in gdm-password gdm-autologin; do
    file=${directory}/${service}
    grep -q '^account .*pam_nologin.so' "$file" ||
        { echo "${file} has no account section with pam_nologin: check how GDM signs in now." >&2; exit 1; }
    if ! grep -q 'guest-locked' "$file"; then
        sed -i '0,/^account /{/^account /i\
# Goldfish OS (build/login-lock.sh): not while the shared account is being reset.\
account     [success=1 default=ignore] pam_succeed_if.so quiet user != guest\
account     requisite     pam_nologin.so file=/run/goldfish/guest-locked
}' "$file"
    fi
    [ "$(grep -A 1 'pam_succeed_if.so quiet user != guest' "$file" | grep -c 'guest-locked')" = 1 ]
done
