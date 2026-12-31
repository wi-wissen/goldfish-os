#!/usr/bin/env bash
# The next start after a failed reset; a home from before the overlay; a full
# disk; a system update that changes the template.
set -euo pipefail
source /repo/.github/test-reset/lib.sh

[ ! -e "$home/essay.txt" ] && [ ! -e /var/tmp/of-guest ] || fail "files of guest survived the restart"
may_sign_in guest || fail "guest is still locked after the restart"
pass "the restart reset guest and unlocked it"

# The boot reset again, as after an update of a device without the overlay
# and with another template.
umount "$home"
echo old > "$home/old-home.txt"
old_template=$(echo "$layers"/template-*)
echo '# changed' >> /usr/share/goldfish/home-template/.goldfish-test
/usr/libexec/goldfish/goldfish-reset-home
[ ! -e "$home/old-home.txt" ] || fail "the old home is still there"
[ -e "$home/.goldfish-test" ] || fail "the changed template is not used"
[ ! -e "$old_template" ] || fail "the old template is still there"
pass "an old home is replaced, a changed template prepared again"

sign_in 'fallocate -l "$(($(df --output=avail --block-size=1 ~ | tail -n 1) - 20000000))" ~/big' || fail "guest could not sign in"
[ "$(df --output=avail --block-size=1M "$layers" | tail -n 1)" -lt 100 ] || fail "the disk is not full (nothing to test)"
sign_out
may_sign_in guest || fail "guest is locked after it filled the disk"
# XFS gives the space of deleted files back a moment later.
for _ in $(seq 100); do
    [ "$(df --output=avail --block-size=1M "$layers" | tail -n 1)" -le 500 ] || break
    sleep 0.1
done
[ "$(df --output=avail --block-size=1M "$layers" | tail -n 1)" -gt 500 ] || fail "the disk is still full: $(df -m "$layers" | tail -n 1); $(du -xsm /var/* "$layers"/* 2> /dev/null | sort -n | tail -n 6 | tr "\n" " ")"
pass "an account that filled the disk can sign in again after signing out"

# A power cut in the middle of preparing the template leaves nothing behind.
mkdir -p "$layers/new-template/x" && echo half > "$layers/new-template/x/half"
mv "$(echo "$layers"/template-*)" "$layers/old/"
umount "$home"
/usr/libexec/goldfish/goldfish-reset-home
[ ! -e "$home/x" ] || fail "a half-made template is used"
[ -d "$home/.var/app/org.mozilla.firefox" ] || fail "the template is not complete"
pass "a half-made template is made again"
