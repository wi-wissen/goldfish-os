# shellcheck shell=bash disable=SC2154 # artifacts, here, work, admin_password: set by run-test.sh
# VM test of signing in on the login screen, check 33. Sourced by
# run-test.sh (section "login") after login-lib.sh; uses its helpers (vm_root,
# as_guest, screenshot, press, run_check, start_vm, ...).
#
#   check 33a guest's account: password field "*", not locked for
#             AccountsService (so the login screen lists it), listed in
#             sepermit.conf, SELinux enforcing, sshd denies guest
#   check 33b the PAM stacks, asked directly (pam-probe.py) after guest
#             has signed out: gdm-password lets guest in without a password and asks nothing, admin
#             only with the right password; login (text console) refuses
#             guest; su to guest fails for another local account (and
#             works for its own account, the control); SSH as guest fails
#             with a key and without a password
#   check 33c log out guest: the login screen lists "Gast", a click on
#             it signs guest in without a password prompt; admin with a
#             wrong password gets no session, with the right one does
#   check 33d device.json "login": "screen" (as Device setup writes it):
#             GDM's runtime configuration switches automatic login off, the
#             start shows the login screen, no session starts by itself, a
#             click on "Gast" signs in; "automatic" again logs guest in
#   check 33e a further local account is listed and needs its password
#   check 33f the power button on the login screen: the extension is
#             active in the login screen's Shell and not in guest's
#             session; a click on the button opens a menu with
#             "Ausschalten" and "Neu starten"; "Neu starten" restarts the
#             VM, "Ausschalten" powers it off. (The power key's setting is
#             not tested: in a VM GNOME always powers off.)
#
# Clicks go through a USB tablet (absolute positions, netdrives-tool.py),
# plugged in for this check. Where a click lands is found with text
# recognition; what a click caused is checked from the system's state
# (logind sessions, the journal, the VM process), never from OCR.

lg_uuid=goldfish-greeter-power@wi-wissen.github.io
vm_ssh "cat > /tmp/goldfish-pam-probe.py" < "$here/pam-probe.py"

monitor "device_add usb-tablet,bus=xhci.0,id=lg-tablet"

lg_account_check() {
    local shadow locked
    shadow=$(vm_root "getent shadow guest | cut -d: -f2")
    [ "$shadow" = '*' ] || fail "guest's password field is '${shadow}', not '*'"
    locked=$(vm_ssh "busctl get-property org.freedesktop.Accounts /org/freedesktop/Accounts/User1000 org.freedesktop.Accounts.User Locked")
    echo "AccountsService: Locked ${locked}"
    [ "$locked" = "b false" ] || fail "AccountsService reports guest as locked (${locked}): the login screen leaves it out"
    vm_ssh "grep -x guest /etc/security/sepermit.conf" || fail "guest is not in /etc/security/sepermit.conf"
    [ "$(vm_ssh getenforce)" = Enforcing ] || fail "SELinux is not enforcing"
    vm_root "sshd -T -C user=guest,host=test,addr=10.0.2.2 | grep -i '^denyusers'" | tee "$artifacts/login-sshd.txt" | grep -qw guest ||
        fail "sshd does not deny guest (login-sshd.txt)"
    pass "check 33a: guest's password field is '*', AccountsService does not report it as locked, it is in sepermit.conf, SELinux is enforcing, sshd denies guest"
}
run_check login-account lg_account_check

# (vm_root feeds sudo's password on stdin, so the probe's password goes
# into the command line, base64-encoded; test passwords only.)
lg_pam() { # service user password
    vm_root "printf '%s' $(printf '%s\n' "$3" | base64 -w 0) | base64 -d | python3 -I /tmp/goldfish-pam-probe.py $1 $2 2>&1" |
        tee -a "$artifacts/login-pam-probes.log" | tail -n 1
}

lg_pam_check() {
    local result key deadline
    # While guest is signed in and until its home is reset, the login screen
    # refuses it (build/login-lock.sh; reset-test.sh checks the refusal).
    lg_logout_guest
    deadline=$((SECONDS + 60))
    while vm_ssh "test -e /run/goldfish/guest-locked"; do
        [ $SECONDS -lt $deadline ] || fail "guest is still locked a minute after signing out"
        sleep 2
    done
    result=$(lg_pam gdm-password guest '')
    [ "$result" = success ] || fail "gdm-password refuses guest without a password: ${result}"
    grep -q "gdm-password guest: success (prompts: none)" "$artifacts/login-pam-probes.log" || fail "gdm-password asked guest for a password (login-pam-probes.log)"
    result=$(lg_pam gdm-password admin wrong-password)
    [ "$result" != success ] || fail "gdm-password lets admin in with a wrong password"
    result=$(lg_pam gdm-password admin "$admin_password")
    [ "$result" = success ] || fail "gdm-password refuses admin with the right password: ${result}"
    result=$(lg_pam login guest '')
    [ "$result" != success ] || fail "login (text console) lets guest in without a password"
    result=$(lg_pam sshd guest '')
    [ "$result" != success ] || fail "the sshd PAM stack lets guest in without a password"
    # su from another local account (not root, which su never asks).
    vm_root "id lgtest > /dev/null 2>&1 || useradd -m lgtest; echo 'lgtest:Lgtest-2026-pw' | chpasswd"
    result=$(vm_root "cd /; printf '\n' | runuser -u lgtest -- su - guest -c id 2>&1; echo rc=\$?")
    echo "su - guest as lgtest: ${result}"
    grep -q 'rc=0' <<< "$result" && fail "another local account can su to guest without a password"
    result=$(vm_root "cd /; printf 'Lgtest-2026-pw\n' | runuser -u lgtest -- su - lgtest -c id 2>&1; echo rc=\$?")
    echo "control, su - lgtest as lgtest with its password: ${result}"
    grep -q 'rc=0' <<< "$result" || fail "control: su with the right password from stdin does not work, so the su check above proves nothing"
    vm_root "userdel -r lgtest" || true
    # SSH as guest: without a password, and with a key in its home.
    sshpass -p '' ssh -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        -o ConnectTimeout=5 -o PubkeyAuthentication=no guest@127.0.0.1 true 2> /dev/null &&
        fail "SSH lets guest in without a password"
    key=$work/lg-key
    [ -f "$key" ] || ssh-keygen -q -t ed25519 -N '' -f "$key"
    vm_ssh "cat > /tmp/lg-key.pub" < "$key.pub"
    vm_root "install -d -m 0700 -o guest -g guest /var/home/guest/.ssh && install -m 0600 -o guest -g guest /tmp/lg-key.pub /var/home/guest/.ssh/authorized_keys"
    ssh -p 2222 -i "$key" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        -o ConnectTimeout=5 -o BatchMode=yes guest@127.0.0.1 true 2> /dev/null && fail "SSH lets guest in with a key in its home"
    vm_root "rm -rf /var/home/guest/.ssh /tmp/lg-key.pub"
    pass "check 33b: gdm-password lets guest in without asking for a password and admin only with the right one; login, the sshd stack, su from another account and SSH (password or key) refuse guest (login-pam-probes.log)"
}
run_check login-pam lg_pam_check

lg_click_check() {
    local since
    lg_logout_guest
    screenshot login-after-logout.png
    lg_click_text Gast login-click-guest.png
    lg_wait_session guest 60 || fail "a click on Gast on the login screen did not sign guest in within a minute (login-click-guest.png)"
    pass "check 33c: after logging out the login screen lists Gast, and a click signs guest in without a password (login-after-logout.png)"
    lg_logout_guest
    lg_click_text Admin login-click-admin.png
    sleep 2
    screenshot login-admin-prompt.png
    since=$(vm_ssh "date '+%Y-%m-%d %H:%M:%S'")
    lg_type wrongpassword1
    press ret
    sleep 8
    [ -z "$(lg_session admin)" ] || fail "admin got a session with a wrong password"
    vm_root "journalctl --since '${since}' --no-pager -o cat | grep -i 'gdm-password:auth' | grep -i 'admin'" | tee "$artifacts/login-admin-wrong.log" | grep -q -i 'failure' ||
        fail "the journal shows no failed gdm-password authentication of admin (login-admin-wrong.log)"
    screenshot login-admin-wrong.png
    lg_type "$admin_password"
    press ret
    lg_wait_session admin 90 || fail "admin did not get a session with the right password (login-admin-wrong.png)"
    pass "check 33c: admin's wrong password is refused (journal), the right one gives a session"
    lg_wait_shell_ready admin
    vm_root "loginctl terminate-session $(lg_session admin)" || true
    lg_wait_greeter
    lg_click_text Gast login-click-guest-2.png
    lg_wait_session guest 60 || fail "after admin's session guest could not be signed in with a click"
    pass "check 33c: after admin logged out, a click on Gast signs guest in again"
}
run_check login-click lg_click_check lg_restore

lg_login_setting_check() {
    lg_set_login screen
    [ "$(vm_ssh "jq -r .login /etc/goldfish/config/device.json")" = screen ] || fail "device.json does not hold \"login\": \"screen\""
    vm_ssh "cat /run/gdm/custom.conf" | tee "$artifacts/login-gdm-runtime.txt" | grep -qx 'AutomaticLoginEnable=false' ||
        fail "GDM's runtime configuration does not switch automatic login off (login-gdm-runtime.txt)"
    [ "$(vm_ssh "grep -c '^AutomaticLoginEnable=True' /etc/gdm/custom.conf")" = 1 ] || fail "the image's /etc/gdm/custom.conf was changed"
    reboot_vm
    # What GDM found at this start: the runtime file, its SELinux label and
    # GDM's own messages (denials included), for the case it signs in anyway.
    vm_root "ls -lZd /run/gdm /run/gdm/custom.conf; cat /run/gdm/custom.conf; journalctl -b --no-pager -o short-monotonic -u gdm.service -u goldfish-device-config.service; journalctl -b --no-pager -o cat | grep -i 'avc.*gdm' || true" \
        > "$artifacts/login-gdm-boot.txt" 2>&1 || true
    grep -q 'xdm_var_run_t.*/run/gdm/custom.conf' "$artifacts/login-gdm-boot.txt" ||
        fail "/run/gdm/custom.conf does not carry GDM's SELinux label at the start (login-gdm-boot.txt)"
    lg_wait_greeter
    sleep 20
    screenshot login-screen-at-start.png
    [ -z "$(lg_session guest)" ] || fail "with \"login\": \"screen\" guest was signed in at the start"
    lg_click_text Gast login-screen-at-start-click.png
    lg_wait_session guest 60 || fail "with \"login\": \"screen\" a click on Gast did not sign guest in"
    pass "check 33d: with \"login\": \"screen\" (written into /run/gdm/custom.conf at boot) the start shows the login screen and no session starts by itself (login-screen-at-start.png); a click on Gast signs in"
    lg_set_login automatic
    reboot_vm
    lg_wait_session guest 180 || fail "with \"login\": \"automatic\" again guest was not signed in automatically after the restart"
    pass "check 33d: back to \"login\": \"automatic\", guest is signed in automatically at the next start"
}
run_check login-setting lg_login_setting_check lg_restore

# A further local account, as a school adds one as admin (Settings -> Users
# runs useradd through AccountsService): it is listed on the login screen and
# needs its password.
lg_third_account_check() {
    local password since
    password=$(openssl rand -hex 8)
    echo "::add-mask::${password}"
    vm_root "useradd -m -c Lehrkraft lgthird && echo 'lgthird:${password}' | chpasswd"
    lg_logout_guest
    lg_click_text Lehrkraft login-third-click.png
    sleep 2
    since=$(vm_ssh "date '+%Y-%m-%d %H:%M:%S'")
    lg_type wrongpassword1
    press ret
    sleep 8
    [ -z "$(lg_session lgthird)" ] || fail "the further account got a session with a wrong password"
    vm_root "journalctl --since '${since}' --no-pager -o cat | grep -i 'gdm-password:auth' | grep -i 'lgthird'" | tee "$artifacts/login-third-wrong.log" |
        grep -q -i 'failure' || fail "the journal shows no failed gdm-password authentication of the further account (login-third-wrong.log)"
    screenshot login-third-wrong.png
    lg_type "$password"
    press ret
    lg_wait_session lgthird 90 || fail "the further account did not get a session with its password (login-third-wrong.png)"
    lg_wait_shell_ready lgthird
    vm_root "loginctl terminate-session $(lg_session lgthird)" || true
    lg_wait_greeter
    lg_remove_user lgthird || fail "the further account could not be removed"
    lg_click_text Gast login-third-guest.png
    lg_wait_session guest 60 || fail "after the further account a click on Gast did not sign guest in"
    pass "check 33e: a further local account is listed on the login screen, a wrong password is refused (journal), its own gives a session; Gast signs in afterwards"
}
run_check login-third-account lg_third_account_check lg_restore

# Where the extension put its power button: the centre it logged last in the
# greeter's journal ("X Y"; the button has no text to find).
lg_power_button_xy() { # greeter-uid
    vm_root "journalctl -b --no-pager -o cat _UID=$1 | grep 'goldfish-greeter-power: button centre at' | tail -n 1" |
        sed -n 's/.*button centre at \([0-9]*\) \([0-9]*\)$/\1 \2/p'
}

lg_click_xy() { # "x y"
    echo "clicking at $1"
    # shellcheck disable=SC2086 # "x y"
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp.sock" $1 || fail "the click through QMP failed"
}

# Opens the power menu on the login screen and proves from a screenshot that
# it lists both entries; sets lg_item_xy to the position of WORD in the menu.
lg_open_power_menu() { # greeter-uid word button-screenshot menu-screenshot
    local xy
    xy=$(lg_power_button_xy "$1")
    [ -n "$xy" ] || fail "the extension did not log where its power button is (login-greeter-extension.log)"
    wake_screen
    screenshot "$3"
    lg_click_xy "$xy"
    sleep 2
    screenshot "$4"
    python3 "$here/netdrives-tool.py" text "$artifacts/$4" Ausschalten > /dev/null ||
        fail "the power menu does not show Ausschalten ($4)"
    python3 "$here/netdrives-tool.py" text "$artifacts/$4" Neu > /dev/null ||
        fail "the power menu does not show Neu starten ($4)"
    lg_item_xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$4" "$2") || fail "could not find '$2' in the power menu ($4)"
}

# Sets lg_name and lg_uid to the active greeter session's user.
lg_greeter_user() {
    read -r lg_name lg_uid <<< "$(lg_greeter)"
    [ -n "$lg_uid" ] || fail "no active greeter session"
    echo "greeter session of ${lg_name} (${lg_uid})"
}

lg_power_button_check() {
    local info qemu_pid started off old
    info=$(as_guest "gdbus call --session --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions \
        --method org.gnome.Shell.Extensions.GetExtensionInfo ${lg_uuid}" 2>&1 || true)
    echo "in guest's session: ${info}"
    grep -q "'state': <1.0>\|'state': <1>" <<< "$info" && fail "the login screen's power button extension is active in guest's session"
    lg_logout_guest
    lg_greeter_user
    vm_root "runuser -u ${lg_name} -- env DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${lg_uid}/bus gdbus call --session \
        --dest org.gnome.Shell.Extensions --object-path /org/gnome/Shell/Extensions \
        --method org.gnome.Shell.Extensions.GetExtensionInfo ${lg_uuid}" > "$artifacts/login-greeter-extension.txt" 2>&1 || true
    cat "$artifacts/login-greeter-extension.txt"
    grep -q "'state': <1.0>\|'state': <1>" "$artifacts/login-greeter-extension.txt" ||
        fail "the power button extension is not active on the login screen (login-greeter-extension.txt)"
    vm_root "journalctl -b --no-pager -o cat _UID=${lg_uid} | grep goldfish-greeter-power" | tee "$artifacts/login-greeter-extension.log" |
        grep -q "power button added to the login screen" || fail "the extension did not add its button to the login dialog (login-greeter-extension.log)"
    # The menu: both entries; Neu starten restarts.
    lg_open_power_menu "$lg_uid" Neu login-power-button.png login-power-menu.png
    old=$(boot_id)
    lg_click_xy "$lg_item_xy"
    wait_for_ssh "$old"
    vm_root "journalctl -b -1 --no-pager -o short-monotonic -u systemd-logind.service | tail -n 40" > "$artifacts/login-restart-journal.log" || true
    grep -q -i -E 'System is rebooting|will reboot now' "$artifacts/login-restart-journal.log" ||
        fail "the previous boot did not end with a restart by logind (login-restart-journal.log)"
    mkdir -p "$artifacts/site-shots"
    cp "$artifacts/login-power-menu.png" "$artifacts/site-shots/login-power-menu.png"
    pass "check 33f: the login screen shows one power button (login-power-button.png); its menu lists Ausschalten and Neu starten (login-power-menu.png), and Neu starten restarted the VM (logind: reboot)"
    # Ausschalten powers off.
    wait_for_desktop
    lg_wait_session guest 180 || fail "guest was not signed in automatically after the restart from the login screen"
    lg_logout_guest
    lg_greeter_user
    lg_open_power_menu "$lg_uid" Ausschalten login-power-button-2.png login-power-menu-2.png
    qemu_pid=$(sudo cat "$work/qemu.pid")
    started=$SECONDS
    lg_click_xy "$lg_item_xy"
    until ! sudo kill -0 "$qemu_pid" 2> /dev/null; do
        [ $((SECONDS - started)) -lt 120 ] || fail "the VM did not power off within 2 minutes after a click on Ausschalten"
        sleep 1
    done
    off=$((SECONDS - started))
    echo "the VM was off ${off} s after the click"
    sudo cp "$artifacts/serial.log" "$artifacts/serial-before-greeter-poweroff.log"
    start_vm
    wait_for_ssh
    vm_root "journalctl -b -1 --no-pager -o short-monotonic -u systemd-logind.service | tail -n 40" > "$artifacts/login-power-journal.log" || true
    grep -q -i -E 'System is powering down|will power off now' "$artifacts/login-power-journal.log" ||
        fail "the previous boot did not end with a power off by logind (login-power-journal.log)"
    wait_for_desktop
    pass "check 33f: the power button extension is active on the login screen (and not in guest's session), and Ausschalten in its menu powered the VM off (logind: power off; the VM was off ${off} s after the click)"
}
run_check login-power-buttons lg_power_button_check lg_restore

monitor "device_del lg-tablet" || true
