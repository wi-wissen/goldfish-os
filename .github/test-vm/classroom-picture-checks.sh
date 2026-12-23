# shellcheck shell=bash disable=SC2154 # sourced: the variables are classroom-show-test.sh's
# The picture of the large view for the website: Klassenraum on the teacher PC
# shows pupil1 with a text open in Marmota Office. Sourced by
# classroom-show-test.sh for GOLDFISH_SHOW_ONLY=picture only
# (classroom-picture-test.sh). Result: site-shots/classroom-view.png.

log "website picture: the large view with a text in Marmota Office"
for pi_app in "flathub org.mozilla.firefox" "--from https://dl.flatpark.org/net.wi7.MarmotaOffice.flatpakref"; do
    vm_root pupil1 "flatpak install --system --noninteractive -y ${pi_app}" >> "$artifacts/picture-install.txt" 2>&1 ||
        { tail -n 5 "$artifacts/picture-install.txt"; die "could not install ${pi_app##* } on r12-02 (picture-install.txt)"; }
done
if [ -n "${GOLDFISH_PREVIEW:-}" ]; then
    # shellcheck source=office-preview.sh
    . "$here/office-preview.sh"
    vm_root pupil1 "$preview_command" || die "the preview of Marmota Office could not be installed on r12-02"
fi
vm_ssh pupil1 "cat > /tmp/Wasserkreislauf.docx" < "$here/office-samples/Wasserkreislauf.docx"
vm_ssh pupil1 "cat > /tmp/marmota-probe.py" < "$here/marmota-probe.py"
vm_root pupil1 "install -o schule -g schule -m 0644 /tmp/Wasserkreislauf.docx /var/home/schule/Downloads/Wasserkreislauf.docx"
in_session pupil1 goldfish-test-office flatpak run net.wi7.MarmotaOffice --remote-debugging-port=9222 /var/home/schule/Downloads/Wasserkreislauf.docx
as_schule pupil1 "python3 -I /tmp/marmota-probe.py dismiss" || { screenshot pupil1 picture-office.png; die "Marmota Office did not open the text on r12-02 (picture-office.png)"; }
sleep 4
screenshot pupil1 picture-office.png
app_cmd "open r12-02 watch"
app_state 20 "s.get('view') and s['view']['device'] == 'r12-02' and s['view']['shown']" picture-view.json ||
    die "the large view of r12-02 did not open (picture-view.json)"
sleep 5
site_shot teacher classroom-view
pass "website picture: the large view shows the text on r12-02 (site-shots/classroom-view.png)"
