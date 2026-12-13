# Checks of the Firefox Flatpak (org.mozilla.firefox from Flathub), sourced by
# run-test.sh in the group "firefox", after check 20. Uses the helpers and
# variables of run-test.sh (vm_root, as_schule, probe, start_probe_firefox,
# firefox_policy, firefox_home, ...).
#
#   20f  packaging: version and commit, policy file and who can write it,
#        a Firefox with a policy from schule's own Flatpak installation is ended
#   20g  default browser for http, https and HTML; menu entry; admin runs it
#   20h  language, add-ons and policies of the running Firefox; H.264/AAC
#        video; file dialog through the portal; download; print dialog
#   20i  a Firefox update keeps the German menus: a profile made by an older
#        Firefox from Flathub, then the update to the current one
#   20j  sizes and times of the first-boot installation

log "check 20f: the Firefox Flatpak, its policy file and who can change it"
vm_ssh "flatpak info --system org.mozilla.firefox; flatpak info --system org.mozilla.firefox.Locale" |
    tee "$artifacts/firefox-flatpak-info.txt"
vm_ssh "cat /usr/share/goldfish/firefox/template-firefox.txt" | tee "$artifacts/firefox-template-version.txt"
vm_ssh "rpm -q firefox" && fail "the Firefox RPM is installed"
policy_stat=$(vm_root "stat -c '%U:%G %a %n' ${firefox_policy} \$(dirname ${firefox_policy}) /var/lib/flatpak/extension /var/lib/flatpak/extension/org.mozilla.firefox.systemconfig")
echo "$policy_stat" | tee "$artifacts/firefox-policy-permissions.txt"
# Owner root, and neither group nor others may write (the last two digits).
if awk '$1 != "root:root" || substr($2, length($2) - 1) ~ /[2367]/ { bad = 1 } END { exit !bad }' <<< "$policy_stat"; then
    fail "the Firefox policy or its directories are writable by others than root (firefox-policy-permissions.txt)"
fi
[ "$(vm_root_succeeds "runuser -u schule -- sh -c 'echo x > ${firefox_policy}' 2> /dev/null")" = no ] ||
    fail "schule can write the Firefox policy"
# schule's own Flatpak installation (~/.local/share/flatpak) can carry an
# extension of the same name, and Flatpak prefers it to the system's (by
# design). goldfish-firefox-guard must end a Firefox that sees such a policy.
user_ext=.local/share/flatpak/extension/org.mozilla.firefox.systemconfig/x86_64/stable/policies
as_schule "mkdir -p ~/${user_ext} && echo '{\"policies\": {\"BlockAboutConfig\": false}}' > ~/${user_ext}/policies.json"
seen=$(as_schule "flatpak run --command=sha256sum org.mozilla.firefox /app/etc/firefox/policies/policies.json" | cut -d ' ' -f 1)
system_sum=$(vm_root "sha256sum ${firefox_policy}" | cut -d ' ' -f 1)
echo "policy seen in schule's sandbox with an extension of schule's own: ${seen}; system policy: ${system_sum}"
[ "$(vm_ssh systemctl is-active goldfish-firefox-guard.service)" = active ] || fail "goldfish-firefox-guard.service is not running"
close_app org.mozilla.firefox # a running Firefox would take over the new start
guard_since=$(vm_ssh date +%s)
wake_screen
in_session goldfish-test-firefox-own-policy flatpak run org.mozilla.firefox
deadline=$((SECONDS + 60))
until vm_ssh "journalctl --no-pager -o cat -u goldfish-firefox-guard.service --since=@${guard_since} | grep -q '^Ended Firefox'"; do
    [ $SECONDS -lt $deadline ] || { screenshot firefox-own-policy.png; fail "Firefox with schule's own policy was not ended within 60 s (firefox-own-policy.png)"; }
    sleep 2
done
sleep 3
firefox_running && fail "Firefox with schule's own policy is still running"
vm_ssh "journalctl --no-pager -o cat -u goldfish-firefox-guard.service --since=@${guard_since}" | tee "$artifacts/firefox-guard.txt"
as_schule "rm -rf ~/.local/share/flatpak/extension"
close_app org.mozilla.firefox
# Without it, Firefox runs and is left alone.
seen=$(as_schule "flatpak run --command=sha256sum org.mozilla.firefox /app/etc/firefox/policies/policies.json" | cut -d ' ' -f 1)
[ -n "$seen" ] && [ "$seen" = "$system_sum" ] || fail "Firefox in schule's sandbox does not read the system's policy"
# A user override cannot replace /app/etc/firefox either.
as_schule "flatpak override --user --filesystem=/tmp org.mozilla.firefox; flatpak run --command=sh org.mozilla.firefox -c 'touch /app/etc/firefox/policies/policies.json'" 2>&1 |
    tee "$artifacts/firefox-policy-write-attempt.txt" || true
as_schule "flatpak override --user --reset org.mozilla.firefox" || true
[ "$(vm_root "sha256sum ${firefox_policy}" | cut -d ' ' -f 1)" = "$system_sum" ] || fail "schule changed the Firefox policy from inside the sandbox"
pass "check 20f: Firefox $(sed -n 's/^ *Version: //p' "$artifacts/firefox-flatpak-info.txt" | head -n 1) from Flathub, no Firefox RPM; the policy is in the Flatpak's extension point, root:root, not writable by schule; a Firefox started with an extension of the same name in schule's own installation (which Flatpak prefers) is ended by goldfish-firefox-guard within seconds (firefox-guard.txt); a user override cannot change the policy file (firefox-policy-permissions.txt)"

# Runs a command in schule's user manager, whose environment (XDG_DATA_DIRS
# with the Flatpak apps) is that of the session, and prints its output in
# English; a plain runuser shell (as_schule) does not see the Flatpak apps.
session_output() { # command
    vm_root "systemd-run --quiet --user --machine=schule@.host --wait --collect --setenv=LC_ALL=C.UTF-8 \
        --property=StandardOutput=truncate:/var/tmp/goldfish-test-out --property=StandardError=append:/var/tmp/goldfish-test-out \
        sh -c $(printf '%q' "$1")" || true
    vm_root "cat /var/tmp/goldfish-test-out"
}

log "check 20g: default browser, menu entry, admin"
defaults=$(session_output "gio mime x-scheme-handler/http; gio mime x-scheme-handler/https; gio mime text/html; xdg-settings get default-web-browser")
echo "$defaults" | tee "$artifacts/firefox-defaults.txt"
[ "$(grep -c 'Default application for .*: org.mozilla.firefox.desktop' <<< "$defaults")" = 3 ] ||
    fail "Firefox is not the default app for http, https and HTML (firefox-defaults.txt)"
vm_ssh "test -f /var/lib/flatpak/exports/share/applications/org.mozilla.firefox.desktop" ||
    fail "the Flatpak's menu entry org.mozilla.firefox.desktop is not exported"
wake_screen
screenshot firefox-taskbar.png
press meta_l
sleep 3
screenshot firefox-startmenu.png
press esc
vm_ssh "flatpak run org.mozilla.firefox --version" | tee "$artifacts/firefox-admin-version.txt" | grep -q "Mozilla Firefox" ||
    fail "admin cannot run Firefox"
pass "check 20g: Firefox is the default app for http, https and HTML; its menu entry is exported (taskbar and start menu: firefox-taskbar.png, firefox-startmenu.png); admin runs it ($(cat "$artifacts/firefox-admin-version.txt"))"

log "check 20h: language, add-ons, video, file dialog, download and printing"
bash "$here/make-test-videos.sh" "$work/ff-videos" > /dev/null
head -c 1048576 /dev/urandom > "$work/ff-videos/test-download.bin"
vm_root "rm -rf /tmp/goldfish-ff-files && mkdir /tmp/goldfish-ff-files"
for file in test-h264.mp4 test-download.bin; do
    vm_ssh "cat > /tmp/goldfish-ff-upload" < "$work/ff-videos/$file"
    vm_root "mv /tmp/goldfish-ff-upload /tmp/goldfish-ff-files/$file && chmod 644 /tmp/goldfish-ff-files/$file"
done
vm_root "systemd-run --quiet --collect --unit=goldfish-test-ff-files python3 -m http.server 8098 --bind 127.0.0.1 --directory /tmp/goldfish-ff-files"
start_probe_firefox goldfish-test-firefox-flatpak
ff_state=$(probe state) || fail "the probe could not read Firefox's state"
echo "$ff_state" | tee "$artifacts/firefox-state.json"
jq -e '.appLocales[0] == "de" and .sysconfd == "/app/etc/firefox" and .policiesStatus == 1
    and ([.addons[] | select(.active) | .id] | contains(["langpack-de@firefox.mozilla.org", "uBlock0@raymondhill.net",
        "myallychou@gmail.com", "qrbeam@wi-wissen.github.io", "idcac-pub@guus.ninja"]))' <<< "$ff_state" > /dev/null ||
    fail "Firefox does not run in German with its policies and all add-ons (firefox-state.json)"
lp_version=$(jq -r '.addons[] | select(.id == "langpack-de@firefox.mozilla.org") | .version' <<< "$ff_state")
[[ "$lp_version" == "$(jq -r .version <<< "$ff_state")".* ]] || fail "the German language pack ${lp_version} does not belong to Firefox $(jq -r .version <<< "$ff_state")"
video=$(probe video http://127.0.0.1:8098/test-h264.mp4) || fail "the probe could not play the H.264 video"
echo "$video" | tee "$artifacts/firefox-video-h264.json"
screenshot firefox-video-h264.png
jq -e '.found and .error == null and .videoWidth == 1280 and .hasAudio == true and .decodedFrames > 50 and .currentTime > 2' <<< "$video" > /dev/null ||
    fail "Firefox does not play H.264 with AAC (firefox-video-h264.json)"
pass "check 20h: Firefox $(jq -r .version <<< "$ff_state") runs in German (language pack ${lp_version}), reads its policies from /app/etc/firefox, all add-ons active; it plays H.264 video with AAC sound ($(jq -r .decodedFrames <<< "$video") frames decoded, firefox-video-h264.png)"
# Download: saved to ~/Downloads (the Flatpak may write there).
probe open http://127.0.0.1:8099/en-test > /dev/null || true
vm_root "rm -f /var/home/schule/Downloads/test-download.bin"
probe open http://127.0.0.1:8098/test-download.bin > /dev/null || true
for _ in $(seq 30); do vm_root "test -s /var/home/schule/Downloads/test-download.bin" && break; sleep 1; done
screenshot firefox-download.png
vm_root "ls -l /var/home/schule/Downloads/" | tee "$artifacts/firefox-downloads.txt"
[ "$(vm_root "stat -c %s /var/home/schule/Downloads/test-download.bin" 2> /dev/null)" = 1048576 ] ||
    fail "the download did not arrive in ~/Downloads (firefox-download.png)"
# The file dialog: through the desktop portal (GNOME's file chooser).
portal_mode=$(jq -r .filePickerPortal <<< "$ff_state")
press ctrl-o
sleep 5
screenshot firefox-filechooser.png
chooser_text=$(ocr firefox-filechooser.png)
portal_procs=$(vm_root "pgrep -a -u schule -f 'xdg-desktop-portal-(gnome|gtk)'" || true)
echo "file picker portal pref: ${portal_mode}; portal processes: ${portal_procs}"
press esc
sleep 2
grep -q -i -E "Öffnen|Abbrechen|Datei" <<< "$chooser_text" || fail "Ctrl+O shows no file dialog (firefox-filechooser.png)"
grep -q "xdg-desktop-portal-gnome" <<< "$portal_procs" || fail "the GNOME portal does not run, so the file dialog is not the portal's"
# Printing: Firefox's print preview; printers come from CUPS (the Flatpak has
# the cups socket), "Als PDF speichern" is always there.
press ctrl-p
sleep 8
screenshot firefox-print.png
print_text=$(ocr firefox-print.png)
press esc
sleep 2
grep -q -i "Drucken" <<< "$print_text" || fail "Ctrl+P shows no print dialog (firefox-print.png)"
grep -q -i "PDF" <<< "$print_text" || fail "the print dialog offers no PDF printer (firefox-print.png)"
pass "check 20h: a download lands in ~/Downloads (firefox-downloads.txt); Ctrl+O opens the file dialog of the desktop portal (pref ${portal_mode}, xdg-desktop-portal-gnome running, firefox-filechooser.png); Ctrl+P opens the print dialog with Save as PDF (firefox-print.png)"
probe quit > /dev/null || true
wait_firefox_closed "quit" firefox-close-failed-3.png
vm_root "systemctl stop goldfish-test-ff-files" || true

log "check 20i: a Firefox update keeps the German menus"
# The devices get the profile from the image, made by the Firefox of the
# build; Flathub then updates Firefox on the device. Simulated: Firefox and
# its language packs at an older commit of Flathub make a profile (with the
# same policy, as the build does), then they are updated to the current
# commit and Firefox starts with that profile.
log_app=$(vm_ssh "LC_ALL=C flatpak remote-info --system --log flathub org.mozilla.firefox")
log_locale=$(vm_ssh "LC_ALL=C flatpak remote-info --system --log flathub org.mozilla.firefox.Locale")
printf '%s\n\n%s\n' "$log_app" "$log_locale" > "$artifacts/firefox-flathub-log.txt"
current_commit=$(vm_ssh "flatpak info --system --show-commit org.mozilla.firefox")
# Commits with their dates: "commit date".
commits_of() { awk '/Commit:/ {c=$2} /Date:/ {print c, $2}'; }
old_line=$(commits_of <<< "$log_app" | sed -n 4p)
old_commit=${old_line%% *}
old_date=${old_line##* }
old_locale=$(commits_of <<< "$log_locale" | awk -v d="$old_date" '$2 == d {print $1; exit}')
echo "current: ${current_commit}; older: ${old_commit} (${old_date}), Locale ${old_locale}"
if [ -z "$old_commit" ] || [ -z "$old_locale" ]; then
    fail "Flathub offers no older commit of Firefox and its language packs to simulate an update (firefox-flathub-log.txt)"
fi
vm_root "flatpak update --system --noninteractive -y --commit=${old_commit} org.mozilla.firefox &&
    flatpak update --system --noninteractive -y --commit=${old_locale} org.mozilla.firefox.Locale" > "$artifacts/firefox-downgrade.log" 2>&1 ||
    { cat "$artifacts/firefox-downgrade.log"; fail "Firefox could not be set to the older commit"; }
old_version=$(vm_ssh "LC_ALL=C flatpak info --system org.mozilla.firefox" | sed -n 's/^ *Version: //p')
vm_root "rm -rf ${firefox_home%/firefox} && runuser -u schule -- mkdir -p ${firefox_home%/firefox}"
start_probe_firefox goldfish-test-firefox-old
for _ in $(seq 60); do
    old_state=$(probe state 2> /dev/null) &&
        jq -e '[.addons[] | select(.active) | .id] | contains(["langpack-de@firefox.mozilla.org", "uBlock0@raymondhill.net",
            "myallychou@gmail.com", "qrbeam@wi-wissen.github.io", "idcac-pub@guus.ninja"])' <<< "$old_state" > /dev/null && break
    sleep 5
done
echo "$old_state" | tee "$artifacts/firefox-state-old.json"
jq -e '.appLocales[0] == "de"' <<< "$old_state" > /dev/null || fail "the older Firefox ${old_version} does not run in German (firefox-state-old.json)"
firefox_tab about:addons firefox-addons-old.png
sleep 5
probe quit > /dev/null || true
wait_firefox_closed "quit" firefox-close-failed-4.png
vm_root "flatpak update --system --noninteractive -y org.mozilla.firefox org.mozilla.firefox.Locale" > "$artifacts/firefox-update.log" 2>&1 ||
    { cat "$artifacts/firefox-update.log"; fail "Firefox could not be updated"; }
[ "$(vm_ssh "flatpak info --system --show-commit org.mozilla.firefox")" = "$current_commit" ] || fail "the update did not return to the current commit"
start_probe_firefox goldfish-test-firefox-updated
new_state=$(probe state) || fail "the probe could not read the state after the update"
echo "$new_state" | tee "$artifacts/firefox-state-updated.json"
firefox_tab about:addons firefox-addons-updated.png
updated_text=$(ocr firefox-addons-updated.png)
policy_errors_updated=$(probe policy-errors) || true
echo "$policy_errors_updated" > "$artifacts/firefox-policy-errors-updated.json"
probe quit > /dev/null || true
wait_firefox_closed "quit" firefox-close-failed-5.png
new_version=$(jq -r .version <<< "$new_state")
new_lp=$(jq -r '.addons[] | select(.id == "langpack-de@firefox.mozilla.org") | "\(.version) active=\(.active)"' <<< "$new_state")
old_lp=$(jq -r '.addons[] | select(.id == "langpack-de@firefox.mozilla.org") | .version' <<< "$old_state")
echo "before: Firefox ${old_version}, language pack ${old_lp}; after the update: Firefox ${new_version}, language pack ${new_lp}"
[ "$(jq -r .version <<< "$old_state")" != "$new_version" ] || echo "::warning::the older commit has the same Firefox version ${new_version}; the update only changed the build"
jq -e '.appLocales[0] == "de" and ([.addons[] | select(.id == "langpack-de@firefox.mozilla.org" and .active) | .version | startswith($v + ".")] | any)' \
    --arg v "$new_version" <<< "$new_state" > /dev/null ||
    fail "after the update to ${new_version} Firefox is not German or its language pack (${new_lp}) is not the new one (firefox-state-updated.json)"
grep -q "Erweiterungen" <<< "$updated_text" || fail "about:addons is not German after the update (firefox-addons-updated.png)"
jq -e '.failures == {}' <<< "$policy_errors_updated" > /dev/null || fail "about:policies has errors after the update (firefox-policy-errors-updated.json)"
pass "check 20i: a profile made by Firefox ${old_version} (Flathub commit ${old_commit:0:12}, language pack ${old_lp}) is German after the update to ${new_version}: the language pack was replaced by ${new_lp}; about:addons in German, no policy errors (firefox-addons-old.png, firefox-addons-updated.png)"
# schule's Firefox profile is the template again only after a restart; the
# checks after this one do not use Firefox.

log "check 20j: first-boot installation, sizes and times"
vm_root "journalctl --no-pager -o short-unix -u goldfish-apps.service" > "$artifacts/goldfish-apps-timed.log"
python3 - "$artifacts/goldfish-apps-timed.log" <<'PY' | tee "$artifacts/apps-install-times.txt"
import re, sys
lines = [l.rstrip("\n") for l in open(sys.argv[1])]
events = []
for l in lines:
    m = re.match(r"^(\d+\.\d+) \S+ \S+: (.*)$", l)
    if m:
        events.append((float(m.group(1)), m.group(2)))
installs = [(t, m) for t, m in events if m.startswith("+ flatpak install")]
for i, (t, m) in enumerate(installs):
    later = [u for u, _ in events if u > t]
    end = installs[i + 1][0] if i + 1 < len(installs) else (later[-1] if later else t)
    print(f"{end - t:7.1f} s  {m.split()[-1]}")
if installs:
    done = [t for t, m in events if "apps of the list are installed" in m]
    if done:
        print(f"total from the first install to 'installed': {done[-1] - installs[0][0]:.0f} s")
PY
pass "check 20j: install times per app (apps-install-times.txt); sizes in flatpak-sizes.txt and first-boot-size.txt"
