# shellcheck shell=bash disable=SC2154,SC2034 # sourced by run-test.sh: artifacts, work and the helpers are its
# Check 35 of run-test.sh (section "layout"): the two desktop layouts of the
# shared account (docs/SPEC.md "Desktop"), only where the dock differs from
# the taskbar that the other checks cover.
#
#   35a the taskbar, the default without "layout" in desktop.json: Alt+Tab
#       goes through the windows, Super+Tab through the apps; the taskbar groups an app's windows into one icon
#       and shows window previews; the start button shows the symbol for all
#       apps; Tiling Assistant is active with its popup; Sushi shows a
#       preview over Files' D-Bus interface
#   35b desktop.json "layout": "dock" changes nothing in the running session
#       (it applies from the next start)
#   35c after a restart: Dash to Dock active, Dash to Panel and ArcMenu not,
#       the session started on the desktop; window buttons on the left,
#       natural scrolling, no hot corner, Alt+Tab still through the windows, no
#       tiling popup; the extensions stay locked; the dock's settings; Quick
#       Settings opens in the top bar, the classroom management's extension
#       is active; Device setup's page Desktop shows "Anordnung"
#   35d after another restart (the home of schule is new) the dock is back
#   35e "taskbar" again: after a restart the taskbar is back
#
# Screenshots: site-shots/layout-taskbar.png and site-shots/layout-dock.png
# (the same Files window in both layouts, for the comparison picture),
# layout-sushi.png, layout-dock-quick-settings.png,
# device-setup-desktop-layout.png.

taskbar_extensions="dash-to-panel@jderose9.github.com arcmenu@arcmenu.com tiling-assistant@leleat-on-github goldfish-desktop-start@wi-wissen.github.io"
dock_extensions="dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx tiling-assistant@leleat-on-github goldfish-desktop-start@wi-wissen.github.io"

# The settings that differ between the layouts, one per line.
layout_settings() {
    as_schule "gsettings get org.gnome.desktop.wm.preferences button-layout
        gsettings get org.gnome.desktop.peripherals.mouse natural-scroll
        gsettings get org.gnome.desktop.peripherals.touchpad natural-scroll
        gsettings get org.gnome.desktop.interface enable-hot-corners
        gsettings get org.gnome.desktop.wm.keybindings switch-windows
        gsettings get org.gnome.desktop.wm.keybindings switch-applications
        gsettings get org.gnome.shell.extensions.tiling-assistant enable-tiling-popup"
}
taskbar_settings="'appmenu:minimize,maximize,close'
false
true
false
['<Alt>Tab']
['<Super>Tab']
true"
dock_settings="'close,minimize,maximize:'
true
true
false
['<Alt>Tab']
['<Super>Tab']
false"

extension_state() { # uuid
    as_schule "env LC_ALL=C.UTF-8 gnome-extensions info $1" 2> /dev/null | sed -n 's/^ *State: //p' || true
}
# Fails unless exactly the extensions of the layout are active among the
# layouts' extensions.
layout_extensions_check() { # taskbar|dock
    local uuid state active=$taskbar_extensions
    [ "$1" = dock ] && active=$dock_extensions
    for uuid in dash-to-panel@jderose9.github.com arcmenu@arcmenu.com dash-to-dock@micxgx.gmail.com blur-my-shell@aunetx tiling-assistant@leleat-on-github; do
        state=$(extension_state "$uuid")
        echo "${uuid}: ${state:-no answer}"
        if [[ " ${active} " == *" ${uuid} "* ]]; then
            [ "$state" = ACTIVE ] || fail "${uuid} is not active in the layout $1 (${state:-no answer})"
        else
            [ "$state" != ACTIVE ] || fail "${uuid} is active in the layout $1"
        fi
    done
}
layout_settings_check() { # taskbar|dock
    local expected=$taskbar_settings settings
    [ "$1" = dock ] && expected=$dock_settings
    settings=$(layout_settings)
    echo "$settings"
    [ "$settings" = "$expected" ] || fail "the settings of the layout $1 are not set in schule's session (${settings//$'\n'/ | })"
}
# The same Files window in both layouts, for the comparison picture: with some
# school files, and with the office apps' icons (without check 16 the
# installation of the apps may still go on).
layout_shot() { # name
    local file deadline=$((SECONDS + 1800))
    until vm_ssh "flatpak info --system net.wi7.MarmotaOffice > /dev/null 2>&1"; do
        [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not install Marmota Office within 30 minutes"
        sleep 10
    done
    for file in Wasserkreislauf.docx Klassenfahrt.xlsx Wasserkreislauf.pptx; do
        put_schule "$here/office-samples/$file" "Downloads/$file"
    done
    # Without the dot beside the clock: closes the messages of goldfish-apps.
    as_schule 'for id in $(seq 60); do gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.CloseNotification "$id"; done' > /dev/null 2>&1 || true
    in_session "goldfish-test-files-$1" nautilus --new-window /var/home/schule/Downloads
    sleep 6
    mkdir -p "$artifacts/site-shots"
    wake_screen
    screenshot "site-shots/layout-$1.png"
    as_schule "nautilus --quit; cd ~/Downloads && rm -f Wasserkreislauf.docx Klassenfahrt.xlsx Wasserkreislauf.pptx" || true
    sleep 2
}
# Writes "layout" into the device's desktop.json the way Device setup does
# (its other keys unchanged).
set_layout() { # taskbar|dock
    local desktop
    desktop=$(vm_ssh "cat /etc/goldfish/config/desktop.json 2> /dev/null || echo '{\"version\": 1}'")
    apply_json "$(jq -c --arg layout "$1" '{desktop: (. + {layout: $layout})}' <<< "$desktop")" > "$artifacts/layout-apply-$1.log" 2>&1 ||
        fail "goldfish-apply-setup refused the layout $1 (layout-apply-$1.log)"
}
# Restarts and waits for schule's desktop with the extensions of the layout.
restart_into() { # taskbar|dock
    reboot_vm
    if [ "$1" = dock ]; then desktop_start_extensions=$dock_extensions; else desktop_start_extensions=$taskbar_extensions; fi
    wait_for_desktop
    vm_root "journalctl -b --no-pager -o cat -u goldfish-device-config.service" | grep -q "^Desktop layout: $1$" ||
        fail "goldfish-apply-setup --boot did not write the layout $1"
}

# Two monitors (GOLDFISH_TEST_HEADS=2, layout-fast-test.sh): a second
# graphics card with its own screen, as a projector next to the display.
screenshot_head2() { # name
    monitor "screendump ${artifacts}/$1 -f png gpu1"
    sleep 1
    sudo chown "$(id -u):$(id -g)" "$artifacts/$1"
}
monitors_seen() {
    as_schule "gdbus call --session --dest org.gnome.Mutter.DisplayConfig --object-path /org/gnome/Mutter/DisplayConfig \
        --method org.gnome.Mutter.DisplayConfig.GetCurrentState" | grep -o -E "\(\('[A-Za-z]+-[A-Za-z]*-?[0-9]+'" | sort -u | wc -l
}
# A clock in a strip of a screenshot: top (GNOME's top bar) or bottom
# (the right end of the taskbar).
clock_in() { # screenshot top|bottom
    python3 - "$artifacts/$1" "$2" "$work/clock.png" << 'EOF'
import sys
from PIL import Image, ImageOps
image = Image.open(sys.argv[1]).convert("L")
box = (700, 0, 1220, 32) if sys.argv[2] == "top" else (1500, 1032, 1920, 1080)
part = ImageOps.invert(image.crop(box))
part.resize((part.width * 4, part.height * 4), Image.LANCZOS).save(sys.argv[3])
EOF
    tesseract "$work/clock.png" - --psm 7 2> /dev/null | grep -q -E '[0-9]{1,2}[:.][0-9]{2}'
}
# Mean difference of a part of two screenshots.
part_diff() { # screenshot screenshot left top right bottom
    python3 - "$artifacts/$1" "$artifacts/$2" "${@:3}" << 'EOF'
import sys
from PIL import Image, ImageChops, ImageStat
box = tuple(map(int, sys.argv[3:7]))
a, b = (Image.open(p).convert("L").crop(box) for p in sys.argv[1:3])
print(round(ImageStat.Stat(ImageChops.difference(a, b)).mean[0], 1))
EOF
}
heads_check() { # taskbar|dock
    local seen start top2 middle
    seen=$(monitors_seen)
    echo "monitors: ${seen}"
    [ "$seen" = 2 ] || fail "GNOME does not see two monitors (${seen})"
    # A window on the first monitor only: the two screenshots must differ
    # there, or both show the same head.
    in_session "goldfish-test-files-heads-$1" nautilus --new-window /var/home/schule/Downloads
    sleep 6
    wake_screen
    screenshot "layout-two-monitors-$1-1.png"
    screenshot_head2 "layout-two-monitors-$1-2.png"
    as_schule "nautilus --quit" || true
    middle=$(part_diff "layout-two-monitors-$1-1.png" "layout-two-monitors-$1-2.png" 300 100 1620 900)
    echo "the two monitors' middles differ by ${middle} (a Files window on the first only)"
    python3 -c "import sys; sys.exit(float(sys.argv[1]) < 10)" "$middle" ||
        fail "the screenshots of the two monitors do not differ where the Files window is (${middle}; layout-two-monitors-$1-*.png)"
    if [ "$1" = taskbar ]; then
        clock_in "layout-two-monitors-taskbar-1.png" bottom || fail "the first monitor's taskbar has no clock (layout-two-monitors-taskbar-1.png)"
        # As Windows 11: a taskbar on each monitor with the start button and the clock.
        clock_in "layout-two-monitors-taskbar-2.png" bottom || fail "the second monitor's taskbar has no clock (layout-two-monitors-taskbar-2.png)"
        start=$(part_diff layout-two-monitors-taskbar-1.png layout-two-monitors-taskbar-2.png 0 1032 48 1080)
        echo "start button, difference between the monitors: ${start}"
        python3 -c "import sys; sys.exit(float(sys.argv[1]) >= 15)" "$start" ||
            fail "the second monitor's taskbar has no start button like the first (difference ${start})"
        heads_note="second monitor: taskbar with start button and clock"
    else
        clock_in "layout-two-monitors-dock-1.png" top || fail "the first monitor has no top bar in the dock layout (layout-two-monitors-dock-1.png)"
        if clock_in "layout-two-monitors-dock-2.png" top; then top2=yes; else top2=no; fi
        heads_note="second monitor: GNOME's top bar ${top2}; the dock only on the first (screenshots)"
    fi
    echo "$heads_note"
}

# One workspace (local.d/00-goldfish-desktop): the settings, and the
# shortcuts that switch or move to another workspace change nothing on the
# screen (a switch would show an empty desktop without the Files window).
workspace_check() { # taskbar|dock
    local settings changed
    settings=$(as_schule "gsettings get org.gnome.mutter dynamic-workspaces; gsettings get org.gnome.desktop.wm.preferences num-workspaces
        gsettings writable org.gnome.desktop.wm.preferences num-workspaces" | tr '\n' ' ')
    [ "$settings" = "false 1 false " ] || fail "the layout $1 does not have one fixed workspace that schule cannot change (${settings})"
    in_session "goldfish-test-files-ws-$1" nautilus --new-window /var/home/schule/Downloads
    sleep 6
    wake_screen
    screenshot "workspace-$1-before.png"
    press meta_l-pgdn
    sleep 1
    press ctrl-alt-down
    sleep 1
    press shift-meta_l-pgdn
    sleep 2
    screenshot "workspace-$1-after.png"
    as_schule "nautilus --quit" || true
    changed=$(part_diff "workspace-$1-before.png" "workspace-$1-after.png" 300 100 1620 1000)
    echo "workspace shortcuts, change of the screen: ${changed}"
    python3 -c "import sys; sys.exit(float(sys.argv[1]) >= 3)" "$changed" ||
        fail "a workspace shortcut changed the screen in the layout $1 (${changed}; workspace-$1-*.png)"
}

# The Super key: the start menu in the taskbar (ArcMenu's hotkey, as on
# Windows 11), GNOME's overview in the dock. Alt+Tab, held: only the window
# switcher, no overview, in both. Two Files windows are open.
keys_check() { # taskbar|dock
    local menu switcher
    in_session "goldfish-test-files-keys-1-$1" nautilus --new-window /var/home/schule/Downloads
    sleep 4
    in_session "goldfish-test-files-keys-2-$1" nautilus --new-window /var/home/schule
    sleep 5
    close_overview
    wake_screen
    screenshot "keys-$1-before.png"
    press meta_l
    sleep 2
    screenshot "keys-$1-super.png"
    if [ "$1" = taskbar ]; then
        [ "$(overview_state)" = false ] || fail "the Super key opened GNOME's overview in the taskbar (keys-taskbar-super.png)"
        menu=$(ocr_changed keys-taskbar-before.png keys-taskbar-super.png | tr -s '[:space:]' ' ')
        echo "Super: ${menu}"
        grep -q -i -E "Alle|Angeheftet|Apps" <<< "$menu" || fail "the Super key did not open the start menu (keys-taskbar-super.png)"
        press esc
    else
        [ "$(overview_state)" = true ] || fail "the Super key did not open GNOME's overview in the dock (keys-dock-super.png)"
        close_overview
    fi
    sleep 2
    # Alt held for five seconds after the Tab: the switcher stays while it is down.
    sudo python3 "$here/netdrives-tool.py" hold "$work/qmp.sock" 5 alt tab &
    local holding=$!
    sleep 2.5
    screenshot "keys-$1-alt-tab.png"
    [ "$(overview_state)" = false ] || fail "Alt+Tab opened GNOME's overview in the layout $1 (keys-$1-alt-tab.png)"
    wait "$holding" || fail "Alt+Tab could not be held through QEMU's QMP"
    switcher=$(part_diff "keys-$1-before.png" "keys-$1-alt-tab.png" 300 300 1620 800)
    echo "Alt+Tab, change of the screen's middle while held: ${switcher}"
    python3 -c "import sys; sys.exit(float(sys.argv[1]) < 3)" "$switcher" ||
        fail "Alt+Tab showed no window switcher in the layout $1 (keys-$1-alt-tab.png)"
    as_schule "nautilus --quit" || true
    sleep 2
}

layout_taskbar_check() {
    local taskbar
    log "check 35a: the taskbar layout (default)"
    # The device's desktop.json names no layout: the taskbar is the default.
    [ "$(vm_ssh "python3 -c 'import json; print(\"layout\" in json.load(open(\"/etc/goldfish/config/desktop.json\")))'")" = False ] ||
        fail "the test's desktop.json should name no layout"
    vm_root "journalctl -b --no-pager -o cat -u goldfish-device-config.service" | grep -q "^Desktop layout: taskbar$" ||
        fail "without \"layout\" in desktop.json, goldfish-apply-setup --boot did not write the taskbar"
    layout_extensions_check taskbar
    layout_settings_check taskbar
    taskbar=$(as_schule "gsettings get org.gnome.shell.extensions.dash-to-panel group-apps
        gsettings get org.gnome.shell.extensions.dash-to-panel show-window-previews
        gsettings get org.gnome.shell.extensions.arcmenu menu-button-icon" | tr '\n' ' ')
    echo "taskbar: ${taskbar}"
    [ "$taskbar" = "true true 'view-app-grid-symbolic' " ] ||
        fail "the taskbar does not group the windows with previews, or the start button is not the symbol for all apps (${taskbar})"
    [ "$(vm_ssh "rpm -q sushi > /dev/null && echo yes")" = yes ] || fail "Sushi is not installed"
    # Files asks Sushi for the preview over D-Bus (the space bar); the same
    # call with a file of schule's home shows its window.
    vm_root "runuser -u schule -- sh -c 'echo Goldfish > /var/home/schule/Downloads/goldfish-preview.txt'"
    as_schule "gdbus call --session --dest org.gnome.NautilusPreviewer --object-path /org/gnome/NautilusPreviewer \
        --method org.gnome.NautilusPreviewer2.ShowFile file:///var/home/schule/Downloads/goldfish-preview.txt '' false ''" \
        > "$artifacts/sushi-call.txt" 2>&1 || fail "Sushi did not answer the preview request ($(head -c 300 "$artifacts/sushi-call.txt"))"
    sleep 4
    wake_screen
    screenshot layout-sushi.png
    as_schule "gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
        --method org.freedesktop.DBus.NameHasOwner org.gnome.NautilusPreviewer" | grep -q true ||
        fail "Sushi is not running after the preview request"
    as_schule "gdbus call --session --dest org.gnome.NautilusPreviewer --object-path /org/gnome/NautilusPreviewer \
        --method org.gnome.NautilusPreviewer2.Close" > /dev/null 2>&1 || true
    vm_root "rm -f /var/home/schule/Downloads/goldfish-preview.txt"
    layout_shot taskbar
    workspace_check taskbar
    keys_check taskbar
    heads_note=""
    [ -z "${GOLDFISH_TEST_HEADS:-}" ] || heads_check taskbar
    pass "check 35a${heads_note:+ (${heads_note}, layout-two-monitors-taskbar-*.png)}: taskbar: Dash to Panel, ArcMenu and Tiling Assistant active, Dash to Dock not; Alt+Tab through the windows, Super+Tab through the apps, tiling popup on; windows grouped with previews; start button with the symbol for all apps; one workspace, its shortcuts change nothing; Super opens the start menu, held Alt+Tab only the window switcher (keys-taskbar-*.png); Sushi shows a preview (layout-sushi.png)"
}

layout_dock_check() {
    local settings classroom shot
    log "check 35b: desktop.json \"layout\": \"dock\" applies from the next start"
    set_layout dock
    sleep 3
    layout_extensions_check taskbar
    pass "check 35b: the running session keeps the taskbar after the layout was changed"
    restart_into dock
    log "check 35c: the dock layout"
    layout_extensions_check dock
    layout_settings_check dock
    [ "$(as_schule "gsettings writable org.gnome.shell enabled-extensions; gsettings writable org.gnome.desktop.wm.preferences button-layout")" = "false
false" ] || fail "schule can change the extensions or the window buttons in the dock layout"
    settings=$(as_schule "for key in dock-position dock-fixed autohide intellihide extend-height show-apps-at-top running-indicator-style show-trash show-mounts show-mounts-only-mounted show-mounts-network multi-monitor; do
        gsettings get org.gnome.shell.extensions.dash-to-dock \$key; done" | tr '\n' ' ')
    echo "Dash to Dock: ${settings}"
    [ "$settings" = "'BOTTOM' true false false false true 'DOTS' true true true false false " ] ||
        fail "Dash to Dock does not have the dock's settings (${settings})"
    blur=$(as_schule "s=org.gnome.shell.extensions.blur-my-shell
        gsettings get \$s.dash-to-dock static-blur; gsettings get \$s.panel static-blur
        gsettings get \$s.panel override-background-dynamically
        for part in overview appfolder lockscreen popup applications; do gsettings get \$s.\$part blur; done" | tr '\n' ' ')
    echo "Blur my Shell: ${blur}"
    [ "$blur" = "true true true false false false false false " ] ||
        fail "Blur my Shell does not have the dock's settings: static blur of dock and top bar, nothing else (${blur})"
    # Quick Settings sits in GNOME's top bar now; the classroom management's
    # extension puts its indicator and its rows for the blocks there.
    classroom=$(extension_state goldfish-classroom@wi-wissen.github.io)
    echo "classroom extension: ${classroom:-not installed}"
    [ -z "$classroom" ] || [ "$classroom" = ACTIVE ] || fail "the classroom management's extension is not active in the dock layout (${classroom})"
    wake_screen
    screenshot layout-dock-before-quick-settings.png
    press meta_l-s
    sleep 2
    screenshot layout-dock-quick-settings.png
    press esc
    sleep 1
    shot=$(ocr_changed layout-dock-before-quick-settings.png layout-dock-quick-settings.png | tr -s '[:space:]' ' ')
    echo "Quick Settings: ${shot}"
    [ -n "${shot// /}" ] || fail "Quick Settings did not open in the dock layout (layout-dock-quick-settings.png)"
    layout_shot dock
    workspace_check dock
    keys_check dock
    heads_note=""
    [ -z "${GOLDFISH_TEST_HEADS:-}" ] || heads_check dock
    show_as_root goldfish-test-device-setup-desktop "goldfish-device-setup --page desktop"
    sleep 8
    screenshot device-setup-desktop-layout.png
    stop_as_root goldfish-test-device-setup-desktop
    ocr device-setup-desktop-layout.png > /dev/null
    # Also the window alone, enlarged: tesseract drops short words such as "Dock".
    image_tool enlarge-box "$artifacts/device-setup-desktop-layout.png" "$work/ocr.png" 400 80 1520 950
    tesseract "$work/ocr.png" - -l deu+eng 2> /dev/null >> "$artifacts/device-setup-desktop-layout.txt" || true
    # And the row of the two cards' labels as one line: next to the chosen
    # radio button even the enlarged window lost "Dock" (run 50862470844,
    # where the page showed it).
    local label_x label_y
    if read -r label_x label_y < <(python3 "$here/netdrives-tool.py" text "$artifacts/device-setup-desktop-layout.png" Taskleiste 400 80 1520 950); then
        image_tool enlarge-box "$artifacts/device-setup-desktop-layout.png" "$work/ocr.png" $((label_x - 200)) $((label_y - 15)) $((label_x + 400)) $((label_y + 15))
        tesseract "$work/ocr.png" - --psm 7 -l deu+eng 2> /dev/null >> "$artifacts/device-setup-desktop-layout.txt" || true
    fi
    for word in Anordnung Taskleiste Dock; do
        grep -q "$word" "$artifacts/device-setup-desktop-layout.txt" ||
            fail "Device setup's page Desktop does not show \"${word}\" (device-setup-desktop-layout.png)"
    done
    pass "check 35c${heads_note:+ (${heads_note}, layout-two-monitors-dock-*.png)}: dock: Dash to Dock active, Dash to Panel and ArcMenu not, started on the desktop; buttons left, natural scrolling, no hot corner, Alt+Tab through the windows as in the taskbar, no tiling popup; one workspace, its shortcuts change nothing; Super opens GNOME's overview, held Alt+Tab only the window switcher (keys-dock-*.png); extensions locked; Quick Settings opens${classroom:+, classroom extension active}; Device setup shows Anordnung"

    log "check 35d: the dock layout survives a restart"
    restart_into dock
    layout_extensions_check dock
    layout_settings_check dock
    pass "check 35d: after another restart (new home of schule) the dock layout is back"

    log "check 35e: back to the taskbar"
    set_layout taskbar
    restart_into taskbar
    layout_extensions_check taskbar
    layout_settings_check taskbar
    pass "check 35e: \"layout\": \"taskbar\" brings the taskbar back after a restart"
}

run_check layout-taskbar layout_taskbar_check
# A failed dock check would leave the device in the dock layout for the
# checks after it (run 50862470844: desktop-start-5 found Dash to Panel off).
layout_back_to_taskbar() {
    set_layout taskbar
    restart_into taskbar
}
run_check layout-dock layout_dock_check layout_back_to_taskbar
desktop_start_extensions=$taskbar_extensions
