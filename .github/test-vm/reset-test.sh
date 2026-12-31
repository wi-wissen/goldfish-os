# shellcheck shell=bash disable=SC2154 # artifacts, here, work: set by run-test.sh
# VM test of the reset after signing out, check 35. Sourced by run-test.sh
# (section "reset") after login-lib.sh. What needs no screen and no SELinux
# is tested without a VM too: .github/test-reset/container-test.sh.
#
#   check 35a the home is an overlay over the template, with the labels of a
#             home below, in and on it; no SELinux denials
#   check 35b files, a stubborn program, a planted service and changed
#             settings of a real session are gone after Abmelden, without a
#             restart; the login screen appears, admin can sign in
#   check 35c Firefox and the Flatpak apps start on the layer, also after a
#             reset, with the prepared profile
#   check 35d a reset that fails locks only guest: the login screen says why,
#             admin signs in; the next start unlocks it
#   check 35e guest has no "switch user"
#   check 35f with "keep_files" on, root finds a file after Abmelden and one
#             after a restart without it, admin and guest cannot read them; a session
#             that is too large is not kept, an old one is deleted

rs_home=/var/home/guest
rs_layers=/var/lib/goldfish/home
monitor "device_add usb-tablet,bus=xhci.0,id=rs-tablet"

# Denials about the home, its layers or the lock since the start.
rs_denials() {
    vm_root "journalctl -b --no-pager -o cat | grep -v COMMAND= | grep -i 'avc:.*denied' | grep -E 'goldfish|guest|overlay|user_home|pam_nologin' || true"
}

rs_labels_check() {
    local wrong
    vm_root "findmnt ${rs_home}; ls -laZ ${rs_home} ${rs_layers} ${rs_layers}/current/files" | tee "$artifacts/reset-labels.txt"
    [ "$(vm_root "findmnt --noheadings --output FSTYPE --mountpoint ${rs_home}")" = overlay ] || fail "guest's home is no overlay"
    vm_root "ls -Zd ${rs_home}" | grep -q user_home_dir_t || fail "the home is not labelled user_home_dir_t"
    # What restorecon would change: nothing (-n only shows it). The SELinux user
    # alone does not count: it says who made a file (the session makes .cache),
    # and Fedora's policy decides nothing by it.
    wrong=$(vm_root "restorecon -RFnv ${rs_home}" | grep -v -E '/\.cache/|/\.config/pulse|/\.local/share/gvfs' |
        grep -v -E ' from [a-z_]+:(\S+) to [a-z_]+:\1$' | head -n 20 || true)
    echo "restorecon would change: ${wrong:-nothing}"
    [ -z "$wrong" ] || fail "files in the home carry other SELinux labels than a home (reset-labels.txt)"
    as_guest "mkdir ~/label-test && touch ~/label-test/file && ls -Z ~/label-test" | grep -q user_home_t || fail "a new file is not labelled user_home_t"
    # A folder of the template can be renamed.
    as_guest "mv ~/.local/share/keyrings ~/.local/share/keyrings-2 && mv ~/.local/share/keyrings-2 ~/.local/share/keyrings" ||
        fail "guest cannot rename a folder of the template"
    [ -z "$(rs_denials | tee "$artifacts/reset-denials-1.txt")" ] || fail "SELinux denied something about the home (reset-denials-1.txt)"
    pass "check 35a: guest's home is an overlay with the labels of a home; folders of the template can be renamed; no SELinux denials"
}
run_check reset-labels rs_labels_check

# Firefox runs with the profile of the template: uBlock Origin is in it.
rs_apps_check() { # name
    local app
    for app in org.mozilla.firefox org.gnome.TextEditor org.gnome.Calculator net.wi7.MarmotaOffice org.localsend.localsend_app; do
        in_session "goldfish-reset-$1-${app##*.}" flatpak run "$app"
        for _ in $(seq 30); do
            as_guest "flatpak ps --columns=application" 2> /dev/null | grep -qx "$app" && break
            sleep 2
        done
        sleep 8
        as_guest "flatpak ps --columns=application" | grep -qx "$app" || fail "${app} does not run on the new home ($1)"
        wake_screen
        screenshot "reset-app-$1-${app##*.}.png"
        close_app "$app"
    done
    vm_root "find ${rs_home}/.var/app/org.mozilla.firefox -name 'uBlock0@raymondhill.net*' | grep -q ." || fail "Firefox runs without the prepared profile ($1)"
    [ -z "$(vm_root "coredumpctl list --no-pager --no-legend --since -10min 2> /dev/null | grep -i firefox || true")" ] || fail "Firefox crashed ($1)"
}

rs_sign_out_check() {
    local boot started stopped
    rs_apps_check before
    boot=$(boot_id)
    as_guest "echo secret > ~/Downloads/essay.txt; echo secret > ~/.hidden; echo planted > ~/.bash_profile; echo x > /var/tmp/rs-guest; echo x > /tmp/rs-guest
        mkdir -p ~/.config/systemd/user ~/.config/autostart
        printf '[Service]\nExecStart=/usr/bin/python3 -c \"import signal,time; signal.signal(15, signal.SIG_IGN); time.sleep(6010)\"\nRestart=always\nTimeoutStopSec=300\n' > ~/.config/systemd/user/rs-planted.service
        printf '[Desktop Entry]\nType=Application\nName=Planted\nExec=/usr/bin/touch /tmp/rs-planted-ran\n' > ~/.config/autostart/planted.desktop
        systemctl --user daemon-reload; systemctl --user start rs-planted.service
        gsettings set org.gnome.desktop.interface color-scheme prefer-dark"
    vm_root "pgrep -u guest -f 'time.sleep.6010'" > /dev/null || fail "the planted service does not run (nothing to test)"
    vm_root "touch /tmp/rs-root /var/tmp/rs-root"
    started=$SECONDS
    lg_logout_guest
    stopped=$SECONDS
    screenshot reset-after-logout.png
    [ "$(boot_id)" = "$boot" ] || fail "the device restarted"
    vm_root "journalctl -b --no-pager -o short-monotonic -u goldfish-guest-session.service -u goldfish-home-cleanup.service -u systemd-logind.service" | tee "$artifacts/reset-sign-out.log"
    [ "$(vm_ssh "systemctl show goldfish-guest-session.service -p Result --value")" = success ] || fail "the reset after signing out failed (reset-sign-out.log)"
    grep -q '^.*Warning: ' "$artifacts/reset-sign-out.log" && fail "the reset after signing out warned (reset-sign-out.log)"
    vm_root "pgrep -a -u guest || pgrep -a -U guest" && fail "programs of guest are still running after signing out"
    [ "$(vm_root_succeeds "test -e ${rs_home}/Downloads/essay.txt || test -e ${rs_home}/.hidden || test -e ${rs_home}/.config/systemd || test -e ${rs_home}/.config/autostart || test -e /tmp/rs-guest || test -e /var/tmp/rs-guest || grep -q planted ${rs_home}/.bash_profile")" = no ] ||
        fail "something of guest is still there after signing out"
    vm_root "test -e /tmp/rs-root && test -e /var/tmp/rs-root && test -f '${rs_home}/Downloads/0 BITTE LESEN.txt'" || fail "a file of root or the note is missing"
    [ -z "$(rs_denials | tee "$artifacts/reset-denials-2.txt")" ] || fail "SELinux denied something (reset-denials-2.txt)"
    vm_root "ls -Z /run/goldfish 2> /dev/null" || true
    lg_click_text Gast reset-click-guest.png
    lg_wait_session guest 60 || fail "guest could not sign in after the reset (reset-click-guest.png)"
    lg_wait_shell_ready guest
    vm_root "ls -Z /run/goldfish/guest-locked" | grep -q xdm_var_run_t || fail "the lock of the login screen does not carry GDM's label"
    # GDM's own program must be able to read it, or guest would not be refused.
    vm_ssh "cat > /tmp/goldfish-pam-probe.py" < "$here/pam-probe.py"
    vm_root "python3 -I /tmp/goldfish-pam-probe.py gdm-password guest account < /dev/null 2>&1" | tee "$artifacts/reset-lock-probe.txt" | grep -q 'noch abgemeldet' ||
        fail "guest is not refused while it is signed in (reset-lock-probe.txt)"
    [ "$(vm_root_succeeds "test -e /tmp/rs-planted-ran")" = no ] || fail "the planted autostart entry ran in the next session"
    [ "$(as_guest "gsettings get org.gnome.desktop.interface color-scheme")" != "'prefer-dark'" ] || fail "a setting survived signing out"
    pass "check 35b: after Abmelden the files, a stubborn planted service and the settings of guest are gone without a restart ($((stopped - started)) s until the login screen was ready), and a click on Gast signs in to a new home (reset-after-logout.png, reset-sign-out.log)"
    rs_apps_check after
    pass "check 35c: Firefox with its prepared profile, Text Editor, Calculator, Marmota Office and LocalSend start on the overlay, before and after a reset"
}
run_check reset-sign-out rs_sign_out_check

rs_switch_check() {
    [ "$(as_guest "gsettings get org.gnome.desktop.lockdown disable-user-switching; gsettings writable org.gnome.desktop.lockdown disable-user-switching" | tr '\n' ' ')" = "true false " ] ||
        fail "guest can switch to another account without signing out"
    pass "check 35e: \"switch user\" is off for guest and guest cannot switch it on"
}
run_check reset-no-switching rs_switch_check

rs_failure_restore() {
    vm_root "chattr -i ${rs_layers}" || true
    reboot_vm
    lg_wait_session guest 180 || true
}
rs_failure_check() {
    [ -n "$(lg_session guest)" ] || fail "guest is not signed in"
    vm_root "chattr +i ${rs_layers}"
    lg_logout_guest
    vm_root "chattr -i ${rs_layers}"
    [ "$(vm_ssh "systemctl is-active goldfish-guest-session.service || true")" = failed ] || fail "the reset did not fail (nothing to test)"
    lg_click_text Gast reset-locked-click.png
    sleep 2
    screenshot reset-locked.png
    ocr reset-locked.png | grep -q -i 'gesperrt' || fail "the login screen does not say that guest is locked (reset-locked.png)"
    sleep 10
    [ -z "$(lg_session guest)" ] || fail "guest got a session although the reset failed"
    vm_root "journalctl -b --no-pager -o cat | grep -v COMMAND= | grep -i 'avc:.*denied.*guest-locked'" && fail "SELinux keeps GDM from reading the lock"
    press esc
    sleep 3
    lg_click_text Admin reset-locked-admin.png
    sleep 2
    lg_type "$admin_password"
    press ret
    lg_wait_session admin 90 || fail "admin could not sign in while guest is locked"
    lg_wait_shell_ready admin
    pass "check 35d: after a reset that failed the login screen refuses guest and says why (reset-locked.png), and admin signs in"
    reboot_vm
    lg_wait_session guest 180 || fail "guest was not signed in after the next start"
    pass "check 35d: the next start resets and unlocks guest"
}
run_check reset-failure rs_failure_check rs_failure_restore

rs_keep_restore() {
    vm_root "printf '%s' '{\"device\": {\"version\": 1, \"room\": \"$(vm_root "hostname" | sed 's/-.*//')\", \"number\": \"$(vm_root "hostname" | sed 's/.*-//')\", \"keep_files\": {\"keep\": \"off\"}}}' | /usr/libexec/goldfish/goldfish-apply-setup -; rm -rf /var/lib/goldfish/kept-files/*" || true
}
rs_keep_check() {
    local kept=/var/lib/goldfish/kept-files name session
    name=$(vm_root "hostname")
    vm_root "printf '%s' '{\"device\": {\"version\": 1, \"room\": \"${name%-*}\", \"number\": \"${name##*-}\", \"keep_files\": {\"keep\": \"on\", \"session_mb\": 20}}}' | /usr/libexec/goldfish/goldfish-apply-setup -" ||
        fail "the setting could not be applied"
    lg_logout_guest
    lg_click_text Gast reset-keep-click.png
    lg_wait_session guest 60 || fail "guest could not sign in"
    as_guest "grep -q aufgehoben ~/Downloads/0*" || fail "the note in Downloads does not say that files are kept"
    as_guest "echo essay > ~/Downloads/essay.txt; echo secret > ~/.hidden"
    lg_logout_guest
    vm_root "for _ in \$(seq 30); do [ -n \"\$(ls ${kept})\" ] && break; sleep 1; done; ls -laRZ ${kept}" | tee "$artifacts/reset-kept.txt"
    session=$(vm_root "ls ${kept}")
    [[ $session =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}.*bis ]] || fail "no session was kept (reset-kept.txt)"
    vm_root "cat '${kept}/${session}/Downloads/essay.txt'" | grep -qx essay || fail "the file was not kept"
    vm_root "runuser -u admin -- cat '${kept}/${session}/Downloads/essay.txt'" > /dev/null 2>&1 && fail "admin can read kept files without the main password"
    vm_root "grep -qx 'admin://${kept} Aufgehobene Dateien' ~admin/.config/gtk-3.0/bookmarks" || fail "Files of admin has no entry for the kept files"
    vm_root "find ${kept} -name '.*'" | grep . && fail "hidden files were kept"

    # Too large: nothing. Then a restart in the middle of a session.
    lg_click_text Gast reset-keep-click-2.png
    lg_wait_session guest 60 || fail "guest could not sign in"
    as_guest "cat '${kept}/${session}/Downloads/essay.txt' || ls ${kept}" > /dev/null 2>&1 && fail "guest can read kept files"
    as_guest "head -c 30000000 /dev/zero > ~/Downloads/large"
    lg_logout_guest
    lg_click_text Gast reset-keep-click-3.png
    lg_wait_session guest 60 || fail "guest could not sign in"
    as_guest "echo restart > ~/Downloads/restart.txt; sync"
    vm_root "touch -d '15 days ago' '${kept}/${session}'"
    reboot_vm
    lg_wait_session guest 180 || fail "guest was not signed in after the restart"
    vm_root "for _ in \$(seq 30); do find ${kept} -name restart.txt | grep -q . && break; sleep 1; done; ls -laR ${kept}" | tee "$artifacts/reset-kept-2.txt"
    vm_root "find ${kept} -name restart.txt" | grep -q . || fail "the file of the session before the restart was not kept (reset-kept-2.txt)"
    vm_root "find ${kept} -name large" | grep . && fail "a session over the limit was kept"
    vm_root "test ! -e '${kept}/${session}'" || fail "a session older than 14 days was not deleted"
    [ -z "$(rs_denials | tee "$artifacts/reset-denials-3.txt")" ] || fail "SELinux denied something (reset-denials-3.txt)"
    pass "check 35f: a forgotten file is kept after Abmelden and after a restart, for root only, with an entry in admin's Files; a too large session is not kept, an old one is deleted (reset-kept.txt, reset-kept-2.txt)"
}
run_check reset-keep-files rs_keep_check rs_keep_restore

monitor "device_del rs-tablet" || true
