# shellcheck shell=bash disable=SC2154 # artifacts, here, work: set by run-test.sh
# Helpers for the login screen, for login-test.sh and reset-test.sh. Sourced
# by run-test.sh before them; uses its helpers (vm_root, as_guest, screenshot,
# press, ...). Clicks need the USB tablet the tests plug in.

# Prints the id of USER's active graphical session (Wayland, not closing).
lg_session() { # user
    vm_ssh "for s in \$(loginctl list-sessions --no-legend | awk '\$3 == \"$1\" {print \$1}'); do
        [ \"\$(loginctl show-session \$s -p Type --value)\" = wayland ] &&
        [ \"\$(loginctl show-session \$s -p Active --value)\" = yes ] &&
        [ \"\$(loginctl show-session \$s -p State --value)\" != closing ] && echo \$s && break; done" || true
}

lg_wait_session() { # user seconds
    local deadline=$((SECONDS + $2))
    while [ $SECONDS -lt $deadline ]; do
        [ -z "$(lg_session "$1")" ] || return 0
        sleep 2
    done
    return 1
}

# The active greeter session: prints "NAME UID".
lg_greeter() {
    vm_ssh "for s in \$(loginctl list-sessions --no-legend | awk '{print \$1}'); do
        [ \"\$(loginctl show-session \$s -p Class --value)\" = greeter ] &&
        [ \"\$(loginctl show-session \$s -p Active --value)\" = yes ] &&
        echo \$(loginctl show-session \$s -p Name --value) \$(loginctl show-session \$s -p User --value) && break; done" || true
}

lg_wait_greeter() {
    local deadline=$((SECONDS + 120))
    while [ $SECONDS -lt $deadline ]; do
        if [ -n "$(lg_greeter)" ]; then
            sleep 10 # the login dialog fades in and loads the user list
            return 0
        fi
        sleep 2
    done
    fail "the login screen did not appear within 2 minutes"
}

# Waits until USER's GNOME Shell has finished starting: every extension
# enabled in the settings is active (GNOME Shell sets ACTIVE only after the
# extension's enable() has returned, also an async one). Ending a session
# while its Shell is still starting tears the Shell down with extension
# loading and enabling in flight, which can abort it (gjs: "mismatched
# hold/release on main loop"); a person does not log out within the first
# second either. Fails after SECONDS (default 90) with what is missing.
lg_wait_shell_ready() { # user [seconds]
    local user=$1 deadline=$((SECONDS + ${2:-90})) uid missing=""
    uid=$(vm_ssh "id -u '$user'")
    while [ $SECONDS -lt $deadline ]; do
        missing=$(vm_root "runuser -u '$user' -- env XDG_RUNTIME_DIR=/run/user/${uid} DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/${uid}/bus \
            python3 -I -c 'import ast, subprocess
def strv(key):
    v = subprocess.run([\"gsettings\", \"get\", \"org.gnome.shell\", key], capture_output=True, text=True, check=True).stdout
    return set(ast.literal_eval(v.removeprefix(\"@as \")))
wanted = strv(\"enabled-extensions\") - strv(\"disabled-extensions\")
r = subprocess.run([\"gnome-extensions\", \"list\", \"--enabled\", \"--active\"], capture_output=True, text=True)
active = set(r.stdout.split()) if r.returncode == 0 else set()
print(\" \".join(sorted(wanted - active)) if r.returncode == 0 else \"(GNOME Shell not on the bus yet)\")'" 2>&1) || missing="(${missing:-no answer})"
        [ -n "$missing" ] || return 0
        sleep 2
    done
    fail "the GNOME Shell of ${user} did not finish starting within ${2:-90} s; not active: ${missing}"
}

# Logs guest out the way the system menu does (gnome-session's Logout,
# mode 1: without the confirmation dialog), and waits for the login screen.
# A session that has just started may not take the request yet; it is sent
# again every 20 seconds.
lg_logout_guest() {
    local deadline=$((SECONDS + 90)) next=0
    [ -z "$(lg_session guest)" ] || lg_wait_shell_ready guest
    while [ -n "$(lg_session guest)" ]; do
        [ $SECONDS -lt $deadline ] || fail "guest's session did not end within 90 s after Logout"
        if [ $SECONDS -ge $next ]; then
            as_guest "setsid -f timeout 10 gdbus call --session --dest org.gnome.SessionManager --object-path /org/gnome/SessionManager \
                --method org.gnome.SessionManager.Logout 1 > /dev/null 2>&1 < /dev/null" || true
            next=$((SECONDS + 20))
        fi
        sleep 2
    done
    lg_wait_greeter
}

# Clicks the first word on a fresh screenshot that starts with WORD.
lg_click_text() { # word screenshot
    local xy
    wake_screen
    screenshot "$2"
    xy=$(python3 "$here/netdrives-tool.py" text "$artifacts/$2" "$1") ||
        fail "could not find '$1' on $2 to click it (text recognition; see the screenshot)"
    echo "clicking '$1' at ${xy}"
    # shellcheck disable=SC2086 # "x y"
    sudo python3 "$here/netdrives-tool.py" click "$work/qmp.sock" $xy || fail "the click through QMP failed"
    sleep 2
}

# Types a string of lower-case letters and digits on the VM's keyboard.
lg_type() { # text
    local i
    for ((i = 0; i < ${#1}; i++)); do
        monitor "sendkey ${1:i:1}"
        sleep 0.1
    done
}

# Sets device.json's "login" through goldfish-apply-setup, as Device setup
# does (room and number as the device has them).
lg_set_login() { # automatic|screen
    local device
    device=$(vm_ssh "jq -c --arg login '$1' '. + {login: \$login}' /etc/goldfish/config/device.json") ||
        fail "device.json cannot be read"
    apply_json "{\"device\": ${device}}" | tee -a "$artifacts/login-setting.log"
}

# Removes a further local account. Its processes outlive the end of its
# session (logind keeps them), so end them first, as an admin does with
# Settings -> Users.
lg_remove_user() { # name
    vm_root "id '$1'" > /dev/null 2>&1 || return 0
    vm_root "loginctl terminate-user '$1'" > /dev/null 2>&1 || true
    vm_root "for i in \$(seq 30); do pgrep -u '$1' > /dev/null || break; sleep 1; done; pkill -KILL -u '$1' || true; sleep 1; userdel -r '$1'"
}

# Back to automatic login, with a session of guest (after a failed check).
lg_restore() {
    lg_remove_user lgthird > /dev/null 2>&1 || true
    if [ "$(vm_ssh "jq -r '.login // \"automatic\"' /etc/goldfish/config/device.json")" != automatic ]; then
        lg_set_login automatic || true
        reboot_vm
    fi
    lg_wait_session guest 180 || { reboot_vm; lg_wait_session guest 180; } || true
}
