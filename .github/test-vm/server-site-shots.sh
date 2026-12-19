# shellcheck shell=bash disable=SC2154 # sourced: artifacts, vm_root and screenshot are the test's
# Pictures for the website (site/img/server/), sourced by the school server
# tests. The checks distribute a test wallpaper (plain orange) to the VMs; the
# website shows the image's own wallpaper, so site_shot puts that one behind
# the windows for the picture and the device's own back afterwards.
#
#   site_shot VM NAME    the screen of VM as artifacts/site-shots/NAME.png
#
# build/site-shots.py turns the folder site-shots/ of a run into the WebP
# files of the site.
site_shot() {
    mkdir -p "$artifacts/site-shots"
    vm_root "$1" "ln -sfn /usr/share/goldfish/wallpaper.jpg /run/goldfish/wallpaper.jpg" > /dev/null
    sleep 4
    screenshot "$1" "site-shots/$2.png"
    vm_root "$1" /usr/libexec/goldfish/goldfish-wallpaper > /dev/null
}
