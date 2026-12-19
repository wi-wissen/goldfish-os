# shellcheck shell=bash disable=SC2154 # sourced: artifacts, work, vm_root and screenshot are the test's
# Pictures for the website (site/img/server/), sourced by the school server
# tests. The checks distribute a test wallpaper (plain orange) to the VMs; the
# website shows the image's own wallpaper, so site_shot puts that one behind
# the windows for the picture and the device's own back afterwards.
#
#   site_shot VM NAME              the screen of VM as artifacts/site-shots/NAME.png
#   site_wallpaper VM image|device the image's wallpaper on VM, or its own again
#
# build/site-shots.py turns the folder site-shots/ of a run into the WebP
# files of the site.
site_wallpaper() { # VM image|device
    if [ "$2" = image ]; then
        vm_root "$1" "ln -sfn /usr/share/goldfish/wallpaper.jpg /run/goldfish/wallpaper.jpg" > /dev/null
    else
        vm_root "$1" /usr/libexec/goldfish/goldfish-wallpaper > /dev/null
    fi
}
site_shot() {
    mkdir -p "$artifacts/site-shots"
    site_wallpaper "$1" image
    # The screen may have gone dark during a long check; the keys of a check
    # that types into a window are not disturbed by a shift.
    echo "sendkey shift" | sudo socat - "UNIX-CONNECT:${work}/monitor-$1.sock" > /dev/null
    sleep 4
    screenshot "$1" "site-shots/$2.png"
    site_wallpaper "$1" device
}
