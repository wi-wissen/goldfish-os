# shellcheck shell=bash
# Pictures of further apps with the taskbar, for the start page of the
# website: desktop and start menu, Firefox, Concat, LocalSend, Device Info and Device setup. Sourced
# by run-test.sh, section "pictures", with its helpers; only on request
# (GOLDFISH_TEST_ONLY=...,pictures), because it checks nothing that the other
# sections do not check. Result: artifacts/site-shots/start-*.png.
#
# A picture that cannot be taken is a warning, not a failure.

mkdir -p "$artifacts/site-shots"

# After a restart, as on every day after the first: the start menu has all
# apps, no message is open and LocalSend does not show what is new.
reboot_vm
wait_for_desktop
sleep 15
wake_screen
screenshot site-shots/desktop.png
press meta_l
sleep 3
screenshot site-shots/startmenu.png
press esc
sleep 2

sp_wait_app() { # app-id
    local deadline=$((SECONDS + 1800))
    until vm_ssh "flatpak info --system $1 > /dev/null 2>&1"; do
        [ $SECONDS -lt $deadline ] || return 1
        sleep 10
    done
}

log "website pictures: Device Info and Device setup"
wake_screen
device_info_screenshot site-shots/start-device-info.png
show_as_root goldfish-test-site-setup goldfish-device-setup
sleep 10
screenshot site-shots/start-device-setup.png
stop_as_root goldfish-test-site-setup

log "website pictures: Firefox"
if sp_wait_app org.mozilla.firefox; then
    wake_screen
    in_session goldfish-test-site-search flatpak run org.mozilla.firefox "'https://duckduckgo.com/?q=wasserkreislauf'"
    sleep 30
    wake_screen
    screenshot site-shots/start-firefox.png
    close_app org.mozilla.firefox
else
    warn "website pictures: Firefox was not installed"
fi

log "website pictures: Concat"
if sp_wait_app app.concat.editor; then
    # A slow zoom into the wallpaper as the video.
    ffmpeg -v error -y -loop 1 -i "$here/../../config/wallpaper.jpg" -t 24 -r 30 \
        -vf "scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160,zoompan=z='1+0.0004*on':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps=30" \
        -c:v libx264 -pix_fmt yuv420p "$work/Eisvogel.mp4"
    put_schule "$work/Eisvogel.mp4" Videos/Eisvogel.mp4
    vm_ssh "cat > /tmp/goldfish-concat-export.py" < "$here/concat-export.py"
    if as_schule "CONCAT_PROJECT=Eisvogel-Film CONCAT_SPLIT=14 python3 /tmp/goldfish-concat-export.py /var/home/schule/Videos/Eisvogel.mp4 /var/home/schule/Videos/Film.mp4" \
        > "$artifacts/site-concat.log" 2>&1; then
        wake_screen
        in_session goldfish-test-site-concat flatpak run app.concat.editor --project /var/home/schule/Videos/Eisvogel-Film
        sleep 20
        screenshot site-shots/start-concat.png
        close_app app.concat.editor
    else
        warn "website pictures: Concat could not make the project (site-concat.log)"
    fi
    vm_root "rm -rf /var/home/schule/Videos"
else
    warn "website pictures: Concat was not installed"
fi

log "website pictures: LocalSend"
if sp_wait_app org.localsend.localsend_app; then
    wake_screen
    in_session goldfish-test-site-localsend flatpak run org.localsend.localsend_app
    sleep 25
    screenshot site-shots/start-localsend.png
    close_app org.localsend.localsend_app
else
    warn "website pictures: LocalSend was not installed"
fi
