# shellcheck shell=bash
# Tries a preview of Marmota Office (the unpacked program of a release, no
# Flatpak) in the session of schule, under GNOME on Wayland. Sourced by
# run-test.sh, section "preview", only on request (office-preview-test.sh).
# The image keeps the Flatpak; nothing of the preview gets into it.
#
# For a text, a table and slides: does the document fill the window after
# opening, after Super+Up (maximised) and after Super+Down (normal again)?
# All results are collected before the test fails.

log "preview: Marmota Office from ${GOLDFISH_PREVIEW_URL##*/}"
# The apps of the list are not needed; their installation would only load the VM.
vm_root "systemctl stop goldfish-apps.service" || true
vm_root "install -d -o schule -g schule /var/tmp/preview && cd /var/tmp/preview &&
    curl -sSfL -o preview.tar.gz '${GOLDFISH_PREVIEW_URL}' && echo '${GOLDFISH_PREVIEW_SHA256}  preview.tar.gz' | sha256sum -c &&
    runuser -u schule -- tar -xzf preview.tar.gz --strip-components=1 && rm preview.tar.gz" ||
    fail "the preview could not be loaded"
pv_missing=$(vm_ssh "ldd /var/tmp/preview/marmota-office | grep 'not found'" || true)
[ -z "$pv_missing" ] || fail "the image lacks libraries of the unpacked program: ${pv_missing}"
put_schule "$here/marmota-probe.py" marmota-probe.py
pv_probe() { as_schule "python3 -I /var/home/schule/marmota-probe.py $1 '${2:-}'"; }
pv_start() { # unit argument
    wake_screen
    in_session "goldfish-test-preview-$1" /var/tmp/preview/marmota --remote-debugging-port=9222 "$2"
}
pv_stop() { as_schule "pkill -f '^/var/tmp/preview/marmota-offic[e]'" || true; sleep 3; }
pv_fills() { # state
    local sizes
    if sizes=$(pv_probe fills 2>&1); then echo "$1: fills ${sizes}"; else echo "$1: WRONG ${sizes}"; fi |
        tee -a "$artifacts/preview-sizes.txt"
}
for file in Wasserkreislauf.docx Klassenfahrt.xlsx Wasserkreislauf.pptx; do
    put_schule "$here/office-samples/$file" "Downloads/$file"
done
# The text three times: the fault depended on the timing.
for run in 1:Wasserkreislauf.docx 2:Klassenfahrt.xlsx 3:Wasserkreislauf.pptx 4:Wasserkreislauf.docx 5:Wasserkreislauf.docx; do
    name=preview-${run%%:*}-${run##*.}
    pv_start "${run%%:*}" "/var/home/schule/Downloads/${run#*:}"
    pv_probe dismiss || { screenshot "$name-not-open.png"; fail "${run#*:} did not open in the preview ($name-not-open.png)"; }
    sleep 4
    screenshot "$name-1-normal.png"
    pv_fills "$name-1-normal"
    press meta_l-up
    sleep 5
    screenshot "$name-2-maximised.png"
    pv_fills "$name-2-maximised"
    press meta_l-down
    sleep 5
    screenshot "$name-3-normal.png"
    pv_fills "$name-3-normal"
    pv_stop
done
log "preview: writing and saving"
pv_start save /var/home/schule/Downloads/Wasserkreislauf.docx
pv_probe type "Vorabversion. " || fail "marmota-probe.py could not write into the document"
press ctrl-s
pv_probe saved || fail "Ctrl+S did not save the document"
pv_stop
vm_root "cat /var/home/schule/Downloads/Wasserkreislauf.docx" > "$work/preview.docx"
unzip -p "$work/preview.docx" word/document.xml | grep -q "Vorabversion" || fail "the saved file does not have the new text"
pass "preview: Ctrl+S writes the change into the DOCX file"
if grep -q ": WRONG" "$artifacts/preview-sizes.txt"; then
    fail "preview: the document does not fill the window: $(sed -n 's/: WRONG.*//p' "$artifacts/preview-sizes.txt" | tr '\n' ' ')(preview-sizes.txt)"
fi
pass "preview: text, table and slides fill the window after opening, maximised and normal again (preview-*.png, preview-sizes.txt)"
