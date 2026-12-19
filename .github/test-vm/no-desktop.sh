# shellcheck shell=bash
# Sourced by the VM tests, after shell-crash.sh.
#
# Two helpers for a boot in which schule does not get its graphical session.
# Both take the command that runs a script as root in the VM as their last
# arguments (vm_root, or vm_root VM in the tests with several VMs), and use
# the variables artifacts and work and the function fail of the sourcing test.
#
# Known causes so far, and how the report names them:
#   - an ordering cycle of the units: systemd deletes a start job to break
#     it, by chance the one of a unit the login screen requires
#     (goldfish-firstboot-setup.service), and gdm.service is never started;
#   - schule's GNOME Shell aborted right after the automatic login (the
#     login screen shows then);
#   - the login screen started and opened schule's session, but the session's
#     programs never ran and the boot splash was never told to quit.

# check_ordering_cycle NAME RUN...
#
# Fails if systemd found an ordering cycle in this boot of the VM NAME (empty
# with one VM). systemd breaks a cycle by deleting a start job, a different
# one from boot to boot: a unit then does not start in some boots only.
# shellcheck disable=SC2154 # artifacts is set by the sourcing test
check_ordering_cycle() {
    local name=$1 cycle
    shift
    cycle=$("$@" "journalctl --no-pager -b -o cat _PID=1 --grep='Found ordering cycle|deleted to break ordering cycle'" 2> /dev/null || true)
    [ -n "$cycle" ] || return 0
    printf '%s\n' "$cycle" > "$artifacts/ordering-cycle${name:+-$name}.txt"
    fail "the units have an ordering cycle${name:+ on the $name VM}; systemd deleted: $(grep -o -E 'Job [^ ]+ deleted' <<< "$cycle" | sort -u | paste -sd, || true) (ordering-cycle${name:+-$name}.txt)"
}

# no_desktop_report NAME RUN...
#
# Saves what is needed to find out why schule has no graphical session: the
# whole journal of this boot, the sessions, the state of the units, and the
# processes of the login screen and the boot splash with their kernel stacks
# (no-desktop[-NAME]-journal.log, -state.txt, -coredumps.txt). Prints one
# line that names the cause as far as the journal shows it. The caller takes
# the screenshot and fails.
# shellcheck disable=SC2154,SC2016 # artifacts is set by the sourcing test; the script expands in the VM
no_desktop_report() {
    local name=$1 prefix journal cause crash
    shift
    prefix="no-desktop${name:+-$name}"
    journal="$artifacts/$prefix-journal.log"
    "$@" "journalctl --no-pager -o short-monotonic -b" > "$journal" 2>&1 || true
    "$@" "coredumpctl --no-pager list" > "$artifacts/$prefix-coredumps.txt" 2>&1 || true
    "$@" '
        echo "== sessions"; loginctl list-sessions --no-legend
        for s in $(loginctl list-sessions --no-legend | awk "{print \$1}"); do loginctl show-session "$s" -p Id -p Name -p Class -p Type -p State -p Active -p VTNr -p Service -p Leader; echo; done
        echo "== foreground console: $(fgconsole 2>&1); boot splash: $(plymouth --ping 2>&1 && echo running || echo not running)"
        echo "== open systemd jobs"; systemctl list-jobs --no-legend
        echo "== failed units"; systemctl --failed --no-legend --plain
        echo "== gdm.service, plymouth-quit-wait.service"; systemctl show gdm.service plymouth-quit-wait.service -p Id -p ActiveState -p SubState -p Result -p ExecMainPID
        echo "== processes"; ps -eo pid,ppid,user,stat,lstart,wchan:32,args | grep -E "PID|gdm|gnome-s|plymouth|Xwayland|user@" | grep -v grep
        for p in $(pgrep -f "gdm|plymouthd|gnome-session|gnome-shell"); do
            echo "== kernel stack of $p ($(tr "\0" " " < /proc/$p/cmdline))"; cat /proc/$p/stack 2>&1
        done
    ' > "$artifacts/$prefix-state.txt" 2>&1 || true

    if crash=$(shell_crash "$journal" 1000 "$artifacts/$prefix-shell-crash.log"); then
        cause="$crash ($prefix-shell-crash.log)"
    elif grep -a -q -E "systemd\[1\]: .* deleted to break ordering cycle" "$journal"; then
        # Only systemd's own lines: sudo logs the command of check_ordering_cycle.
        cause="ordering cycle of the units, systemd deleted: $(grep -a -o -E 'systemd\[1\]: .*Job [^ ]+ deleted' "$journal" | grep -o -E 'Job [^ ]+ deleted' | sort -u | paste -sd, || true)"
    elif grep -a -q "Dependency failed for gdm.service" "$journal"; then
        cause="a unit the login screen requires failed: $(grep -a -o -E 'Failed to start [^ ]+' "$journal" | sort -u | paste -sd, || true)"
    elif ! grep -a -q -E "Start(ing|ed) gdm.service" "$journal"; then
        cause="gdm.service was not started in this boot"
    elif grep -a -q -E "gdm-autologin.*session opened for user schule" "$journal"; then
        cause="the login screen opened schule's session, but GNOME Shell did not start"
    elif grep -a -q -E "New session .* of user 'gdm-greeter' with class 'greeter'" "$journal"; then
        cause="the login screen shows instead of the automatic login (device.json \"login\": \"screen\", or schule's session ended)"
    else
        cause="the login screen started, but did not open schule's session"
    fi
    echo "$cause ($prefix-journal.log, $prefix-state.txt, $prefix-coredumps.txt)"
}
