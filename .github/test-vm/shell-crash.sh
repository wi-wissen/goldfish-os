# shellcheck shell=bash
# Sourced by the VM tests and the stick test.
#
# shell_crash JOURNAL USER_ID EXCERPT
#
# Looks in JOURNAL (journalctl output or the journal on the serial console)
# for a GNOME Shell of the user USER_ID that ended abnormally, as
# systemd-coredump reports it. If there is one, it writes the journal lines of
# that GNOME Shell and of systemd-coredump (with the stack traces) to EXCERPT,
# prints one line that names the crash and the last fatal line GNOME Shell
# wrote before it (for example a failed assertion), and returns 0. Without a
# crash it returns 1 and writes nothing.
shell_crash() {
    local journal=$1 uid=$2 excerpt=$3 line pid signal reason
    line=$(grep -a -m 1 -E "Process [0-9]+ \(gnome-shell\) of user ${uid} (terminated abnormally|dumped core)" "$journal") ||
        return 1
    pid=$(sed -E 's/.*Process ([0-9]+) \(gnome-shell\).*/\1/' <<< "$line")
    signal=$(grep -a -m 1 -o -E "Process ${pid} \(gnome-shell\) of user ${uid} terminated abnormally with signal [^,]+" "$journal" |
        sed 's/.*with signal //' || true)
    reason=$(grep -a -E "gnome-shell\[${pid}\]: .*(assertion|Fatal|Bail out|ERROR:)" "$journal" | tail -n 1 |
        sed -E 's/.*gnome-shell\[[0-9]+\]: //' || true)
    grep -a -E "gnome-shell\[${pid}\]|systemd-coredump\[|^[[:space:]]*(Stack trace of thread|#[0-9]+ )" "$journal" > "$excerpt" || true
    echo "GNOME Shell of user ${uid} (pid ${pid}) crashed${signal:+ with signal ${signal}}: ${reason:-no fatal line before the crash}"
}

# In the VM tests (with vm_ssh, vm_root, fail, work and artifacts):
# fails if schule's GNOME Shell crashed in any boot the journal holds, with
# the crash and its fatal line; the journal lines go to shell-crash.log.
# shellcheck disable=SC2154 # work and artifacts are set by the sourcing test
check_shell_crash() {
    local crash
    vm_root "journalctl --no-pager -o short-monotonic _COMM=gnome-shell + SYSLOG_IDENTIFIER=gnome-shell + SYSLOG_IDENTIFIER=systemd-coredump" \
        > "$work/journal-shell.log" 2>&1 || true
    if crash=$(shell_crash "$work/journal-shell.log" "$(vm_ssh id -u schule)" "$artifacts/shell-crash.log"); then
        fail "${crash} (shell-crash.log)"
    fi
}
