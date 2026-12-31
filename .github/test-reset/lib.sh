# shellcheck shell=bash
# Helpers of the checks in checks/, which run inside the test container.
home=/var/home/guest
layers=/var/lib/goldfish/home
locked=/run/goldfish/guest-locked

pass() { echo "PASS: $*"; }
fail() {
    echo "FAIL: $*" >&2
    exit 1
}

# Whether the login screen lets a user in at the moment (the account part of
# GDM's PAM service, and its message). The part before it needs SELinux for
# guest, which a container does not have.
login_screen() { # user
    python3 -I /repo/.github/test-vm/pam-probe.py gdm-password "$1" account < /dev/null 2>&1
}
may_sign_in() { [ "$(login_screen "$1" | tail -n 1)" = success ]; }

# A session of guest as GDM opens one (session.py): systemd-logind starts the
# runtime directory and the user manager. The command runs in the session.
sign_in() { # shell-command
    systemctl reset-failed guest-login.service 2> /dev/null || true
    rm -f /tmp/signed-in
    systemd-run --quiet --unit=guest-login --expand-environment=no \
        python3 -I /repo/.github/test-reset/session.py guest "$1
        touch /tmp/signed-in; exec sleep infinity"
    for _ in $(seq 100); do
        if [ -e /tmp/signed-in ] && [ "$(systemctl is-active user@1000.service)" = active ]; then
            rm -f /tmp/signed-in
            return 0
        fi
        [ "$(systemctl is-active guest-login.service)" = active ] || return 1
        sleep 0.1
    done
    return 1
}

# Ends the session as GDM does: its worker closes it. Waits for the reset.
sign_out() {
    local started
    started=$(date +%s%N)
    echo end > /run/goldfish-test-end
    for _ in $(seq 400); do
        case "$(systemctl is-active goldfish-guest-session.service)" in
            active | activating | deactivating) sleep 0.1 ;;
            *) break ;;
        esac
    done
    echo "signed out and reset after $((($(date +%s%N) - started) / 1000000)) ms"
}

# Another account; /etc is new in every container.
id admin > /dev/null 2>&1 || useradd --no-create-home admin
install -d -m 0700 -o admin -g admin /var/home/admin
