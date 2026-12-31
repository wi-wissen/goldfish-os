#!/usr/bin/env bash
# A reset that fails after a sign-out locks only the shared account, until
# the next start (30-restart.sh).
set -euo pipefail
source /repo/.github/test-reset/lib.sh

sign_in 'echo secret > ~/essay.txt' || fail "guest could not sign in"
# The layer cannot be taken away.
chattr +i "$layers"
sign_out
chattr -i "$layers"
[ -e "$locked" ] || fail "the account is not locked"
login_screen guest | grep -q 'message: „Gast“ konnte nicht zurückgesetzt werden und ist bis zum nächsten Neustart gesperrt' ||
    fail "the login screen does not say that guest is locked"
may_sign_in guest && fail "guest can sign in"
may_sign_in admin || fail "admin cannot sign in"
sign_in 'true' && fail "a session of guest started"
systemctl start user@1000.service 2> /dev/null && fail "guest's user manager started without a reset"
[ "$(systemctl is-active gdm.service)" = active ] || fail "the login screen is not running"
systemd-run --quiet --unit=admin-login --property=PAMName=gdm-password --property=User=admin sleep infinity
sleep 2
[ "$(systemctl is-active user@"$(id -u admin)".service)" = active ] || fail "admin has no session"
systemctl stop admin-login.service
# For 30-restart.sh.
echo x > /var/tmp/of-guest
chown guest /var/tmp/of-guest
pass "a failed reset locks guest with a text; GDM runs on and admin can sign in"
