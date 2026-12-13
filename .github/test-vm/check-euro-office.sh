# TRIAL (Euro-Office next to LibreOffice): checks of the Euro-Office Desktop
# Editors Flatpak (nl.euro_office.desktopeditors from Flathub), sourced by
# run-test.sh at the end of the group "office", after check 21 (LibreOffice).
# Uses the helpers of run-test.sh and of check 21 (shows_words, the test
# documents in $work/docx).
#
#   EO-1 package: version, permissions, sizes
#   EO-2 MIME defaults: LibreOffice stays the default for Office files
#   EO-3 first start in schule's session: German, first-run dialogs, start
#        page, window buttons, where it keeps its settings
#   EO-4 the preset from the home template (gray theme, each document in a
#        window of its own, system title bar) and the custom title bar
#   EO-5 Writer/Calc/Impress equivalents with the test documents (screenshots)
#   EO-6 edit and save .docx, .xlsx, .pptx; the formats stay OOXML
#   EO-7 page breaks of the Word test document (Aptos, Calibri, Arial) via its
#        converter x2t, fonts used
#   EO-8 file dialog (portal or its own) and print dialog
#   EO-9 a file outside the folders its sandbox may read

eo=nl.euro_office.desktopeditors
eo_var=/var/home/schule/.var/app/$eo
eo_conf=$eo_var/config/euro-office/DesktopEditors.conf

# Euro-Office has no shortcut that quits it (Ctrl+Q does nothing), so the
# test ends it with flatpak kill and removes the recovery copies it keeps of
# the open documents, which it would otherwise offer at the next start.
eo_close() {
    close_app "$eo"
    vm_root "rm -rf ${eo_var}/data/euro-office/desktopeditors/recover/*" || true
    sleep 2
}
eo_open() { # screenshot unit file...
    local shot=$1 unit=$2
    shift 2
    wake_screen
    in_session "$unit" flatpak run "$eo" "$@"
    sleep 25
    screenshot "$shot"
    press meta_l-up
    sleep 4
    screenshot "${shot%.png}-max.png"
    vm_root "pgrep -a -u schule -f 'euro-office/DesktopEditors'" >> "$artifacts/eo-processes.txt" 2>&1 || true
}

# Runs a command in schule's user manager, whose environment (XDG_DATA_DIRS
# with the Flatpak apps) is that of the session, and prints its output in
# English; a plain runuser shell (as_schule) does not see the Flatpak apps.
session_output() { # command
    vm_root "systemd-run --quiet --user --machine=schule@.host --wait --collect --setenv=LC_ALL=C.UTF-8 \
        --property=StandardOutput=truncate:/var/tmp/goldfish-test-out --property=StandardError=append:/var/tmp/goldfish-test-out \
        sh -c $(printf '%q' "$1")" || true
    vm_root "cat /var/tmp/goldfish-test-out"
}

log "EO-1: the Euro-Office package"
vm_ssh "flatpak info --system $eo; flatpak info --system --show-permissions $eo" | tee "$artifacts/eo-flatpak-info.txt"
vm_ssh "flatpak list --system --app --columns=application,version,size | grep -i -E 'euro|libreoffice'" | tee "$artifacts/eo-sizes.txt"
grep -q -E '^shared=.*network' "$artifacts/eo-flatpak-info.txt" && echo "Euro-Office has network access" || echo "Euro-Office has no network access (no shared=network)"
pass "EO-1: Euro-Office $(sed -n 's/^ *Version: //p' "$artifacts/eo-flatpak-info.txt" | head -n 1) installed (eo-flatpak-info.txt, eo-sizes.txt)"

log "EO-2: which app opens Office files"
mime=$(session_output "for t in application/vnd.openxmlformats-officedocument.wordprocessingml.document application/vnd.openxmlformats-officedocument.spreadsheetml.sheet application/vnd.openxmlformats-officedocument.presentationml.presentation application/vnd.oasis.opendocument.text application/pdf text/plain text/csv text/markdown application/epub+zip application/vnd.oasis.opendocument.graphics; do gio mime \$t | head -n 1; done")
echo "$mime" | tee "$artifacts/eo-mime-defaults.txt"
grep -q -E 'wordprocessingml\.document.*: org\.libreoffice\.LibreOffice\.writer\.desktop' "$artifacts/eo-mime-defaults.txt" &&
    grep -q -E 'spreadsheetml\.sheet.*: org\.libreoffice\.LibreOffice\.calc\.desktop' "$artifacts/eo-mime-defaults.txt" &&
    grep -q -E 'presentationml\.presentation.*: org\.libreoffice\.LibreOffice\.impress\.desktop' "$artifacts/eo-mime-defaults.txt" ||
    fail "LibreOffice is not the default for .docx/.xlsx/.pptx any more (eo-mime-defaults.txt)"
pass "EO-2: LibreOffice stays the default for .docx/.xlsx/.pptx (eo-mime-defaults.txt lists every type checked)"

log "EO-3: first start in schule's session"
vm_root "ls -la ${eo_var}/config/euro-office/ 2>&1; cat ${eo_conf} 2>&1" | tee "$artifacts/eo-conf-template.txt"
eo_open eo-start.png goldfish-test-eo-start
start_text=$(ocr eo-start.png)
vm_root "find ${eo_var} -maxdepth 6 -not -path '*/cache/*' -not -path '*Cache*' | head -n 80" > "$artifacts/eo-files-after-start.txt" 2>&1 || true
vm_root "cat ${eo_conf}" > "$artifacts/eo-conf-after-start.txt" 2>&1 || true
cat "$artifacts/eo-conf-after-start.txt"
eo_close
shows_words "$start_text" "Dokument" || echo "::warning::the start page shows no German word 'Dokument' (eo-start.png)"
pass "EO-3: Euro-Office started (eo-start.png, maximised eo-start-max.png); settings after the first start: eo-conf-after-start.txt; its files: eo-files-after-start.txt"

log "EO-5/6: the test documents"
# The same Word test document as for LibreOffice; a spreadsheet and a
# presentation made by LibreOffice from plain sources.
# The Flatpak may read only the XDG folders Documents and Downloads (in German
# "Dokumente", ~/Documents is outside its sandbox: a file there given on the
# command line opens as a new empty document, see eo-outside.png). Files
# elsewhere reach it through the document portal, as from Files (EO-9).
docs=$(as_schule "xdg-user-dir DOCUMENTS")
docs_rel=${docs#/var/home/schule/}
echo "schule's documents folder: ${docs}"
eo_dir=${docs}/eo-test
for file in test.docx reference.docx control.docx; do
    put_schule "$work/docx/$file" "${docs_rel}/eo-test/$file"
done
printf 'Fach;Note;Gewicht\nMathematik;2;3\nDeutsch;1;2\nEnglisch;3;2\nSumme;=SUMME(B2:B4);\n' > "$work/eo-table.csv"
put_schule "$work/eo-table.csv" "${docs_rel}/eo-test/table.csv"
cat > "$work/eo-slides.fodp" <<'FODP'
<?xml version="1.0" encoding="UTF-8"?>
<office:document xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0" office:version="1.3" office:mimetype="application/vnd.oasis.opendocument.presentation">
 <office:body><office:presentation>
  <draw:page draw:name="Folie1">
   <draw:frame svg:x="2cm" svg:y="2cm" svg:width="24cm" svg:height="3cm"><draw:text-box><text:p>Der Wasserkreislauf</text:p></draw:text-box></draw:frame>
   <draw:frame svg:x="2cm" svg:y="6cm" svg:width="24cm" svg:height="8cm"><draw:text-box><text:p>Verdunstung, Kondensation, Niederschlag</text:p></draw:text-box></draw:frame>
  </draw:page>
 </office:presentation></office:body>
</office:document>
FODP
put_schule "$work/eo-slides.fodp" "${docs_rel}/eo-test/slides.fodp"
as_schule "cd ${eo_dir} && timeout 300 flatpak run org.libreoffice.LibreOffice --headless --convert-to xlsx table.csv --infilter=CSV:59,34,76,1 && timeout 300 flatpak run org.libreoffice.LibreOffice --headless --convert-to pptx slides.fodp" ||
    fail "LibreOffice could not make the test spreadsheet and presentation"
as_schule "cd ${eo_dir} && cp test.docx edit.docx && cp table.xlsx edit.xlsx && cp slides.pptx edit.pptx && ls -l"
eo_open eo-writer.png goldfish-test-eo-writer "${eo_dir}/test.docx"
writer_text=$(ocr eo-writer.png)
eo_close
eo_open eo-calc.png goldfish-test-eo-calc "${eo_dir}/table.xlsx"
eo_close
eo_open eo-impress.png goldfish-test-eo-impress "${eo_dir}/slides.pptx"
eo_close
shows_words "$writer_text" "Start" "Einf.gen" || echo "::warning::the document editor shows no German tabs Start/Einfügen (eo-writer.png)"
pass "EO-5: the test documents in Euro-Office (eo-writer-max.png, eo-calc-max.png, eo-impress-max.png); LibreOffice for comparison: lo-writer-max.png, lo-calc-max.png, lo-impress-max.png"

# Edit and save: type a word at the start and save with Ctrl+S.
eo_edit() { # file screenshot
    local before after
    before=$(vm_root "stat -c %Y ${eo_dir}/$1")
    wake_screen
    in_session "goldfish-test-eo-edit-${1%%.*}-${1##*.}" flatpak run "$eo" "${eo_dir}/$1"
    sleep 25
    case $1 in
        *.pptx) press tab ret ctrl-home ;; # select the first text box and edit it
        *) press ctrl-home ;;
    esac
    for letter in g o l d f i s c h; do press "$letter"; done
    case $1 in
        *.xlsx) press ret ;;
        *) press spc ;;
    esac
    sleep 2
    press ctrl-s
    sleep 6
    screenshot "$2"
    eo_close
    after=$(vm_root "stat -c %Y ${eo_dir}/$1")
    echo "$1: modified ${before} -> ${after}"
    [ "$after" != "$before" ]
}
saved=""
for file in edit.docx edit.xlsx edit.pptx; do
    if eo_edit "$file" "eo-save-${file##*.}.png"; then saved="$saved $file"; fi
done
vm_root "cd ${eo_dir} && ls -l && file edit.docx edit.xlsx edit.pptx && for f in edit.docx edit.xlsx edit.pptx; do echo \"== \$f\"; unzip -l \$f | head -n 12; unzip -p \$f 'word/document.xml' 'xl/sharedStrings.xml' 'ppt/slides/slide1.xml' 2>/dev/null | grep -o -i 'goldfisch' | head -n 1; done" \
    > "$artifacts/eo-saved-files.txt" 2>&1 || true
cat "$artifacts/eo-saved-files.txt"
echo "saved by Euro-Office:${saved}"
pass "EO-6: edited and saved with Ctrl+S:${saved:- none} (eo-save-*.png, eo-saved-files.txt shows format and the typed word)"

log "EO-7: page breaks of the Word test document, fonts"
# Euro-Office keeps the fonts it found at its first start in its data
# directory (AllFonts.js, font_selection.bin). Its converter x2t lays out
# documents with the same engine as the editor.
fonts_js=$(vm_root "find ${eo_var} -name AllFonts.js | head -n 1")
echo "AllFonts.js of Euro-Office: ${fonts_js:-none}"
if [ -n "$fonts_js" ]; then
    vm_root "grep -o '\"[^\"]*\\(Intos\\|Carlito\\|Liberation\\|Aptos\\|Calibri\\|Arial\\)[^\"]*\"' ${fonts_js} | sort -u | head -n 40" | tee "$artifacts/eo-fonts-found.txt" || true
    # x2t converts as the editor saves: to PDF (513) and to ODF text (67).
    x2t() { # name source-file target-file format
        cat > "$work/x2t-$1.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<TaskQueueDataConvert>
<m_sFileFrom>$2</m_sFileFrom>
<m_sFileTo>$3</m_sFileTo>
<m_nFormatTo>$4</m_nFormatTo>
<m_sAllFontsPath>${fonts_js}</m_sAllFontsPath>
<m_sFontDir>$(dirname "$fonts_js")</m_sFontDir>
<m_sThemeDir>/app/euro-office/editors/sdkjs/slide/themes</m_sThemeDir>
<m_bDontSaveAdditional>true</m_bDontSaveAdditional>
</TaskQueueDataConvert>
XML
        put_schule "$work/x2t-$1.xml" "${docs_rel}/eo-test/x2t-$1.xml"
        as_schule "flatpak run --command=sh $eo -c 'cd /app/euro-office/converter && LD_LIBRARY_PATH=/app/euro-office/converter:/app/euro-office timeout 300 ./x2t ${eo_dir}/x2t-$1.xml; echo x2t exit code \$?'" \
            > "$artifacts/eo-x2t-$1.log" 2>&1 || true
        cat "$artifacts/eo-x2t-$1.log"
    }
    for name in test reference control; do
        x2t "$name" "${eo_dir}/${name}.docx" "${eo_dir}/eo-${name}.pdf" 513
    done
    x2t test-odt "${eo_dir}/test.docx" "${eo_dir}/eo-test.odt" 67
    mkdir -p "$artifacts/eo-pdf"
    for name in test reference control; do
        vm_root "cat ${eo_dir}/eo-${name}.pdf" > "$artifacts/eo-pdf/${name}.pdf" 2> /dev/null || rm -f "$artifacts/eo-pdf/${name}.pdf"
    done
    # The ODF file Euro-Office writes, laid out by LibreOffice.
    if vm_root "test -s ${eo_dir}/eo-test.odt"; then
        vm_root "cat ${eo_dir}/eo-test.odt" > "$artifacts/eo-pdf/eo-test.odt"
        as_schule "cd ${eo_dir} && timeout 300 flatpak run org.libreoffice.LibreOffice --headless --convert-to pdf --outdir lo-of-eo eo-test.odt" || true
        vm_root "cat ${eo_dir}/lo-of-eo/eo-test.pdf" > "$artifacts/eo-pdf/odt-in-libreoffice.pdf" 2> /dev/null || rm -f "$artifacts/eo-pdf/odt-in-libreoffice.pdf"
    fi
fi
if [ -s "$artifacts/eo-pdf/test.pdf" ] && [ -s "$artifacts/eo-pdf/reference.pdf" ] && [ -s "$artifacts/eo-pdf/control.pdf" ]; then
    pdffonts "$artifacts/eo-pdf/test.pdf" | tee "$artifacts/eo-test-fonts.txt"
    if python3 "$here/compare-pdfs.py" same "$artifacts/eo-pdf/test.pdf" "$artifacts/eo-pdf/reference.pdf"; then
        eo_breaks="same page breaks as the reference (Intos, Carlito, Liberation Sans)"
    else
        eo_breaks="DIFFERENT page breaks from the reference"
    fi
    if python3 "$here/compare-pdfs.py" different "$artifacts/eo-pdf/control.pdf" "$artifacts/eo-pdf/reference.pdf"; then
        eo_control="the control document differs, so the comparison can fail"
    else
        eo_control="the control document has the same breaks: the comparison proves nothing"
    fi
    pass "EO-7: Euro-Office (x2t) lays out test.docx with ${eo_breaks}; ${eo_control}; fonts in its PDF: $(awk 'NR > 2 {print $1}' "$artifacts/eo-test-fonts.txt" | sort -u | paste -s -d ' ')"
    if [ -s "$artifacts/eo-pdf/odt-in-libreoffice.pdf" ]; then
        if python3 "$here/compare-pdfs.py" same "$artifacts/eo-pdf/odt-in-libreoffice.pdf" "$artifacts/eo-pdf/reference.pdf"; then
            odt_note="the ODF text file it writes keeps these page breaks in LibreOffice"
        else
            odt_note="the ODF text file it writes has DIFFERENT page breaks in LibreOffice"
        fi
    else
        odt_note="no ODF text file written (eo-x2t-test-odt.log)"
    fi
    pass "EO-7: ODF: ${odt_note} (eo-pdf/eo-test.odt, eo-pdf/odt-in-libreoffice.pdf); PDF export: eo-pdf/test.pdf"
else
    echo "::warning::EO-7: x2t made no PDFs (eo-x2t-*.log); page breaks not compared"
    pass "EO-7: NOT CHECKED: x2t made no PDFs (eo-x2t-*.log); fonts Euro-Office found: eo-fonts-found.txt"
fi

log "EO-8: file dialog and print dialog"
eo_open eo-dialogs.png goldfish-test-eo-dialogs "${eo_dir}/test.docx"
press ctrl-o
sleep 5
screenshot eo-filechooser.png
portal_procs=$(vm_root "pgrep -a -u schule -f 'xdg-desktop-portal-(gnome|gtk)'" || true)
echo "portal processes: ${portal_procs}"
press esc
sleep 2
press ctrl-p
sleep 8
screenshot eo-print.png
press esc
sleep 2
eo_close
pass "EO-8: file dialog (eo-filechooser.png) and print dialog (eo-print.png) for the maintainer to look at"

log "EO-9: a file outside Documents and Downloads"
put_schule "$work/docx/test.docx" "outside-test.docx"
# Given on the command line: outside the sandbox.
eo_open eo-outside.png goldfish-test-eo-outside /var/home/schule/outside-test.docx
eo_close
# Opened as Files opens it (the desktop entry, %U): through the document portal.
wake_screen
in_session goldfish-test-eo-portal gio launch /var/lib/flatpak/exports/share/applications/$eo.desktop /var/home/schule/outside-test.docx
sleep 25
screenshot eo-portal.png
vm_root "pgrep -a -u schule -f 'euro-office/DesktopEditors'" | tee -a "$artifacts/eo-processes.txt" || true
eo_close
pass "EO-9: a file outside Documents/Downloads given on the command line (eo-outside.png) and opened through the desktop entry as Files does (eo-portal.png); command lines in eo-processes.txt"

log "EO-4: the custom title bar (Euro-Office's own window buttons)"
vm_root "sed -i 's/^titlebar=.*/titlebar=custom/' ${eo_conf} && grep titlebar ${eo_conf}" || true
eo_open eo-custom-titlebar.png goldfish-test-eo-custom "${eo_dir}/test.docx"
eo_close
vm_root "cat ${eo_conf}" > "$artifacts/eo-conf-end.txt" 2>&1 || true
pass "EO-4: with titlebar=system (template): eo-writer.png; with titlebar=custom: eo-custom-titlebar.png; settings at the end: eo-conf-end.txt"
