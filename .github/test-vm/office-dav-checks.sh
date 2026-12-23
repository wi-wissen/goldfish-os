# shellcheck shell=bash disable=SC2154 # artifacts, here: set by run-test.sh
# Marmota Office on WebDAV drives: a plain server (Apache mod_dav) and a
# Nextcloud. Sourced by run-test.sh, section "officedav", only on request
# (office-dav-test.sh).
#
#   - an existing DOCX saved several times: the change is on the server
#     each time, and no .bak or .tmp file is left there
#   - Save As with a new name, then saved again and opened again
#   - the server is gone, or (Nextcloud) the quota is used up: the app says
#     so, the file on the server stays whole, and the next save works
#   - the file is renamed in the app, then changed and saved
#   - the file was changed on the server meanwhile: the app does not
#     overwrite it
#   - Nextcloud: the file keeps its ID, its shares and its older versions,
#     also when it is renamed
#
# All results go to office-dav.txt; the test fails at the end. The servers
# run on the runner, which the VM reaches as 10.0.2.2 ("schulserver"); the
# accounts exist only on these throw-away servers.

od_user=max.muster
od_password=Test2026geheim    # test value of the throw-away test servers
od_srv=/srv/goldfish-dav
od_app=net.wi7.MarmotaOffice
od_result() { echo "$1: $2" | tee -a "$artifacts/office-dav.txt"; } # OK|WRONG|INFO text

deadline=$((SECONDS + 2400))
until vm_root "jq -e --arg a ${od_app} '.installed | index(\$a)' /var/lib/goldfish/apps-state.json" > /dev/null 2>&1; do
    [ $SECONDS -lt $deadline ] || fail "goldfish-apps did not install ${od_app} within 40 minutes"
    sleep 10
done
if [ -n "${GOLDFISH_PREVIEW:-}" ]; then
    # shellcheck source=office-preview.sh
    source "$here/office-preview.sh"
    vm_root "$preview_command" || fail "the preview of Marmota Office could not be installed"
    od_result INFO "with the preview ${preview_url##*/}"
fi

log "Marmota Office on WebDAV: the test servers"
sudo apt-get install -y -q apache2 apache2-utils > "$artifacts/office-dav-apt.log" 2>&1 || fail "apache2 could not be installed on the runner"
sudo install -d -o www-data -m 0755 "$od_srv" "$od_srv/dav"
sudo htpasswd -bc /etc/apache2/goldfish-test.htpasswd "$od_user" "$od_password" 2> /dev/null
sudo tee /etc/apache2/sites-available/goldfish-dav.conf > /dev/null <<EOF
Listen 8088
<VirtualHost *:8088>
    CustomLog ${od_srv}/access.log combined
    Alias /dav ${od_srv}/dav
    <Directory ${od_srv}/dav>
        Dav On
        AuthType Basic
        AuthName "Goldfish test"
        AuthUserFile /etc/apache2/goldfish-test.htpasswd
        Require valid-user
    </Directory>
</VirtualHost>
EOF
sudo a2enmod -q dav dav_fs auth_basic > /dev/null
sudo a2ensite -q goldfish-dav > /dev/null
sudo systemctl restart apache2
sudo podman run --detach --name nextcloud --publish 8089:80 --env SQLITE_DATABASE=nextcloud \
    --env NEXTCLOUD_ADMIN_USER="$od_user" --env NEXTCLOUD_ADMIN_PASSWORD="$od_password" \
    --env NEXTCLOUD_TRUSTED_DOMAINS="schulserver 127.0.0.1" docker.io/library/nextcloud:stable-apache > /dev/null
for _ in $(seq 60); do
    curl -s http://127.0.0.1:8089/status.php | grep -q '"installed":true' && break
    sleep 5
done
od_result INFO "Nextcloud $(curl -s http://127.0.0.1:8089/status.php | jq -r .versionstring)"
od_occ() { sudo podman exec --user www-data "$@"; } # [podman options] nextcloud php occ ...
od_occ --env OC_PASS="$od_password" nextcloud php occ user:add --password-from-env lena.beispiel || fail "Nextcloud did not make the second account"
vm_root "echo '10.0.2.2 schulserver' >> /etc/hosts"

od_nc=http://127.0.0.1:8089
od_curl() { curl -sS -u "${od_user}:${od_password}" -H "OCS-APIRequest: true" "$@"; }
# The file on the server, as another program would load it.
od_get() { # apache|nextcloud name output-file
    if [ "$1" = apache ]; then od_curl -f -o "$3" "http://127.0.0.1:8088/dav/$2"
    else od_curl -f -o "$3" "$od_nc/remote.php/dav/files/$od_user/$2"; fi
}
od_put() { # apache|nextcloud name: the sample under that name
    if [ "$1" = apache ]; then od_curl -f -T "$here/office-samples/Wasserkreislauf.docx" "http://127.0.0.1:8088/dav/$2"
    else od_curl -f -T "$here/office-samples/Wasserkreislauf.docx" "$od_nc/remote.php/dav/files/$od_user/$2"; fi
}
od_server() { # apache|nextcloud stop|start
    if [ "$1" = apache ]; then sudo systemctl "$2" apache2
    else
        sudo podman "$2" nextcloud > /dev/null
        [ "$2" = stop ] || for _ in $(seq 30); do
            curl -s "$od_nc/status.php" | grep -q '"installed":true' && break
            sleep 2
        done
    fi
}
od_names() { # apache|nextcloud: the names on the server
    if [ "$1" = apache ]; then sudo ls -A "$od_srv/dav"
    else sudo podman exec nextcloud ls -A "/var/www/html/data/$od_user/files"; fi
}
od_requests() { # apache|nextcloud: the writing requests so far
    if [ "$1" = apache ]; then sudo cat "$od_srv/access.log"; else sudo podman logs nextcloud 2>&1; fi |
        grep -oE '"(PUT|MOVE|COPY|DELETE|POST) [^ ]+ HTTP/[0-9.]+" [0-9]+' | grep "dav" || true
}
od_has() { # apache|nextcloud name text: within 15 s, a whole DOCX with the text
    local n
    for n in $(seq 15); do
        if od_get "$1" "$2" "$work/od.docx" 2> /dev/null && unzip -tqq "$work/od.docx" > /dev/null 2>&1 &&
            unzip -p "$work/od.docx" word/document.xml | grep -q "$3"; then
            echo "$n"
            return 0
        fi
        sleep 1
    done
    return 1
}
od_probe() { as_schule "python3 -I /var/home/schule/marmota-probe.py $1 '${2:-}'"; }
# Ctrl+S; succeeds if the app then has no unsaved changes. Otherwise a
# screenshot, and the message is closed.
od_save() { # screenshot
    press ctrl-s
    if as_schule "MARMOTA_PROBE_TIMEOUT=40 python3 -I /var/home/schule/marmota-probe.py saved" > /dev/null 2>&1; then return 0; fi
    screenshot "$1"
    press ret
    sleep 2
    return 1
}
od_fileid() { # [name]
    od_curl -X PROPFIND -H "Depth: 0" -H "Content-Type: text/xml" \
        --data '<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns"><d:prop><oc:fileid/></d:prop></d:propfind>' \
        "$od_nc/remote.php/dav/files/$od_user/${1:-Wasserkreislauf.docx}" | grep -oP '(?<=<oc:fileid>)[0-9]+' || true
}
od_shares() { od_curl "$od_nc/ocs/v2.php/apps/files_sharing/api/v1/shares?format=json" | jq -c '[.ocs.data[] | {id, share_type, path, file_source}] | sort'; }
od_versions() { od_curl -X PROPFIND -H "Depth: 1" "$od_nc/remote.php/dav/versions/$od_user/versions/$1" | grep -oP '(?<=<d:href>)[^<]+/versions/[0-9]+/[0-9]+' || true; }

put_schule "$here/marmota-probe.py" marmota-probe.py
for od_kind in apache nextcloud; do
    log "Marmota Office on WebDAV: ${od_kind}"
    if [ "$od_kind" = apache ]; then od_uri="dav://${od_user}@schulserver:8088/dav/"
    else od_uri="dav://${od_user}@schulserver:8089/remote.php/dav/files/${od_user}/"; fi
    od_put "$od_kind" Wasserkreislauf.docx > /dev/null || fail "the document could not be put on the ${od_kind} server"
    as_schule "printf '%s\\n' '${od_password}' | gio mount '${od_uri}'" > /dev/null || fail "${od_uri} could not be mounted"
    od_path=$(as_schule "python3 -I -c 'import sys; from gi.repository import Gio; print(Gio.File.new_for_uri(sys.argv[1]).get_path())' '${od_uri}'")
    od_result INFO "${od_kind}: ${od_path}"
    if [ "$od_kind" = nextcloud ]; then
        for od_share in "shareType=0&shareWith=lena.beispiel" "shareType=3"; do
            od_curl -f -X POST -d "path=/Wasserkreislauf.docx&${od_share}" "$od_nc/ocs/v2.php/apps/files_sharing/api/v1/shares" > /dev/null ||
                fail "Nextcloud did not share the document (${od_share})"
        done
        od_id=$(od_fileid) od_shared=$(od_shares)
        od_result INFO "nextcloud: file ID ${od_id}, shares ${od_shared}"
    fi
    wake_screen
    in_session "goldfish-test-dav-${od_kind}" flatpak run --file-forwarding "$od_app" --remote-debugging-port=9222 @@ "'${od_path%/}/Wasserkreislauf.docx'" @@
    od_probe dismiss || { screenshot "office-dav-${od_kind}-open.png"; fail "Marmota Office did not open the document (office-dav-${od_kind}-open.png)"; }

    for n in $(seq 8); do
        od_before=$(od_requests "$od_kind" | wc -l)
        od_probe type "Speicherung${n}. " > /dev/null || fail "the probe could not write into the document"
        if ! od_save "office-dav-${od_kind}-save${n}.png"; then
            od_result WRONG "${od_kind}: save ${n}: refused by the app (office-dav-${od_kind}-save${n}.png)"
        elif s=$(od_has "$od_kind" Wasserkreislauf.docx "Speicherung${n}\\."); then
            od_result OK "${od_kind}: save ${n}: on the server (look ${s}); requests: $(od_requests "$od_kind" | tail -n "+$((od_before + 1))" | sed 's|"\([A-Z]*\) .*/\([^/ ]*\) HTTP[^"]*" |\1 \2 |' | tr '\n' ',')"
        else
            od_result WRONG "${od_kind}: save ${n}: the app says saved, the change is not on the server"
        fi
        # Nextcloud keeps one version for every ten seconds at first.
        sleep 11
    done
    screenshot "office-dav-${od_kind}-saved.png"
    od_left=$(od_names "$od_kind" | grep -E '\.(bak|tmp)$' || true)
    if [ -z "$od_left" ]; then od_result OK "${od_kind}: no .bak or .tmp on the server"
    else od_result WRONG "${od_kind}: left on the server: $(tr '\n' ' ' <<< "$od_left")"; fi

    if [ "$od_kind" = nextcloud ]; then
        if [ "$(od_fileid)" = "$od_id" ]; then od_result OK "nextcloud: the file ID is the same"
        else od_result WRONG "nextcloud: the file ID was ${od_id}, is now $(od_fileid)"; fi
        if [ "$(od_shares)" = "$od_shared" ]; then od_result OK "nextcloud: both shares are the same"
        else od_result WRONG "nextcloud: shares now: $(od_shares)"; fi
        if curl -sf -u "lena.beispiel:${od_password}" -o "$work/lena.docx" "$od_nc/remote.php/dav/files/lena.beispiel/Wasserkreislauf.docx" &&
            unzip -p "$work/lena.docx" word/document.xml | grep -q 'Speicherung8\.'; then
            od_result OK "nextcloud: the second account reads the last change through the share"
        else od_result WRONG "nextcloud: the second account does not see the last change"; fi
        mapfile -t od_list < <(od_versions "$(od_fileid)" | sort -t/ -k8)
        od_first=no
        for v in "${od_list[@]}"; do
            od_curl -f -o "$work/version" "$od_nc$v" && cmp -s "$work/version" "$here/office-samples/Wasserkreislauf.docx" && od_first=yes
        done
        if [ "${#od_list[@]}" -ge 4 ] && [ "$od_first" = yes ]; then
            od_result OK "nextcloud: ${#od_list[@]} versions, the first one is the original document"
        else od_result WRONG "nextcloud: ${#od_list[@]} versions, the original among them: ${od_first}"; fi

        log "Marmota Office on WebDAV: the quota is used up"
        od_occ nextcloud php occ user:setting "$od_user" files quota "1 KB"
        rm -f "$work/before.docx" "$work/after.docx"
        od_get nextcloud Wasserkreislauf.docx "$work/before.docx"
        od_probe type "Ohneplatz. " > /dev/null
        if od_save office-dav-quota.png; then od_result WRONG "nextcloud: quota used up, but the app says saved"
        else od_result OK "nextcloud: quota used up: the app does not say saved (office-dav-quota.png)"; fi
        if od_get nextcloud Wasserkreislauf.docx "$work/after.docx" && cmp -s "$work/before.docx" "$work/after.docx"; then
            od_result OK "nextcloud: quota used up: the file on the server is unchanged"
        else od_result WRONG "nextcloud: quota used up: the file on the server changed ($(stat -c %s "$work/before.docx") -> $(stat -c %s "$work/after.docx" 2> /dev/null || echo none) bytes)"; fi
        od_occ nextcloud php occ user:setting "$od_user" files quota none
        sleep 5
        od_probe type "Mitplatz. " > /dev/null
        if od_save office-dav-quota-again.png && od_has nextcloud Wasserkreislauf.docx 'Mitplatz\.' > /dev/null; then
            od_result OK "nextcloud: with a free quota Ctrl+S saves again"
        else od_result WRONG "nextcloud: with a free quota Ctrl+S does not save (office-dav-quota-again.png)"; fi
    fi

    log "Marmota Office on WebDAV: the server is gone (${od_kind})"
    rm -f "$work/before.docx" "$work/after.docx"
    od_get "$od_kind" Wasserkreislauf.docx "$work/before.docx"
    od_stat() { as_schule "stat -c 'inode %i size %s mtime %Y' '${od_path%/}/Wasserkreislauf.docx'" 2>&1; }
    od_inode=$(od_stat)
    od_server "$od_kind" stop
    od_probe type "Ohneserver. " > /dev/null
    if od_save "office-dav-${od_kind}-gone.png"; then od_result WRONG "${od_kind}: server gone, but the app says saved"
    else od_result OK "${od_kind}: server gone: the app does not say saved (office-dav-${od_kind}-gone.png)"; fi
    od_server "$od_kind" start
    if od_get "$od_kind" Wasserkreislauf.docx "$work/after.docx" && cmp -s "$work/before.docx" "$work/after.docx"; then
        od_result OK "${od_kind}: server gone: the file on the server is unchanged"
    else od_result WRONG "${od_kind}: server gone: the file on the server changed"; fi
    sleep 5
    od_result INFO "${od_kind}: the file in the mount before: ${od_inode}; now: $(od_stat || true)"
    # Without a further change: the one made while the server was gone.
    if od_save "office-dav-${od_kind}-again.png" && od_has "$od_kind" Wasserkreislauf.docx 'Ohneserver\.' > /dev/null; then
        od_result OK "${od_kind}: server back: Ctrl+S brings the change to the server"
    else od_result WRONG "${od_kind}: server back: Ctrl+S does not save (office-dav-${od_kind}-again.png)"; fi

    log "Marmota Office on WebDAV: renaming the file (${od_kind})"
    if od_renamed=$(od_probe rename Umbenannt 2>&1); then od_result OK "${od_kind}: renamed to ${od_renamed}"
    else od_result WRONG "${od_kind}: ${od_renamed}"; fi
    sleep 2
    screenshot "office-dav-${od_kind}-renamed.png"
    if od_names "$od_kind" | grep -q '^Umbenannt\.docx$' && ! od_names "$od_kind" | grep -q '^Wasserkreislauf\.docx$'; then
        od_result OK "${od_kind}: the file has only its new name on the server"
    else od_result WRONG "${od_kind}: renamed, on the server: $(od_names "$od_kind" | grep docx | tr '\n' ' ')"; fi
    od_probe type "Nachname. " > /dev/null
    if od_save "office-dav-${od_kind}-renamed-save.png" && od_has "$od_kind" Umbenannt.docx 'Nachname\.' > /dev/null; then
        od_result OK "${od_kind}: Ctrl+S saves into the renamed file"
    else od_result WRONG "${od_kind}: Ctrl+S does not save into the renamed file (office-dav-${od_kind}-renamed-save.png)"; fi
    if [ "$od_kind" = nextcloud ]; then
        if [ "$(od_fileid Umbenannt.docx)" = "$od_id" ]; then od_result OK "nextcloud: renamed and saved: the file ID is the same"
        else od_result WRONG "nextcloud: renamed and saved: the file ID was ${od_id}, is now $(od_fileid Umbenannt.docx)"; fi
        if [ "$(od_shares)" = "${od_shared//Wasserkreislauf/Umbenannt}" ]; then od_result OK "nextcloud: renamed and saved: both shares are there"
        else od_result WRONG "nextcloud: renamed and saved: shares now: $(od_shares)"; fi
        od_result INFO "nextcloud: renamed and saved: $(od_versions "$od_id" | wc -l) versions"
    fi

    log "Marmota Office on WebDAV: the file is changed by someone else (${od_kind})"
    od_put "$od_kind" Umbenannt.docx > /dev/null || fail "the document could not be replaced on the ${od_kind} server"
    sleep 5
    od_probe type "Eigenes. " > /dev/null
    if od_save "office-dav-${od_kind}-foreign.png"; then od_result WRONG "${od_kind}: changed by someone else, but the app says saved"
    else od_result OK "${od_kind}: changed by someone else: the app does not say saved (office-dav-${od_kind}-foreign.png)"; fi
    if od_get "$od_kind" Umbenannt.docx "$work/after.docx" && cmp -s "$work/after.docx" "$here/office-samples/Wasserkreislauf.docx"; then
        od_result OK "${od_kind}: changed by someone else: that version is still on the server"
    else od_result WRONG "${od_kind}: changed by someone else: that version is gone"; fi

    log "Marmota Office on WebDAV: Save As on ${od_kind}"
    press f12
    sleep 4
    press ret
    sleep 6
    press shift-n e u
    sleep 1
    screenshot "office-dav-${od_kind}-saveas.png"
    press ret
    if od_has "$od_kind" Neu.docx 'Eigenes\.' > /dev/null; then od_result OK "${od_kind}: Save As made Neu.docx"
    else od_result WRONG "${od_kind}: Save As did not make a whole Neu.docx (office-dav-${od_kind}-saveas.png)"; fi
    sleep 3
    screenshot "office-dav-${od_kind}-saveas-after.png"
    od_probe type "Neuerstand. " > /dev/null
    if od_save "office-dav-${od_kind}-saveas-save.png" && od_has "$od_kind" Neu.docx 'Neuerstand\.' > /dev/null; then
        od_result OK "${od_kind}: Ctrl+S saves into Neu.docx"
    else od_result WRONG "${od_kind}: Ctrl+S does not save into Neu.docx (office-dav-${od_kind}-saveas-save.png)"; fi
    close_app "$od_app"
    in_session "goldfish-test-dav-${od_kind}-2" flatpak run --file-forwarding "$od_app" --remote-debugging-port=9222 @@ "'${od_path%/}/Neu.docx'" @@
    if od_probe pages > "$work/pages.txt" 2>&1 && grep -q 'Neuerstand' "$work/pages.txt"; then od_result OK "${od_kind}: Neu.docx opens again with the last change"
    else od_result WRONG "${od_kind}: Neu.docx opened again: $(tail -n 2 "$work/pages.txt" | tr '\n' ' ')"; fi
    screenshot "office-dav-${od_kind}-reopened.png"
    close_app "$od_app"
    od_result INFO "${od_kind}: at the end on the server: $(od_names "$od_kind" | tr '\n' ' ')"
    od_requests "$od_kind" > "$artifacts/office-dav-${od_kind}-requests.txt"
    as_schule "gio mount -u '${od_uri}'" || true
done
if grep -q "^WRONG" "$artifacts/office-dav.txt"; then
    fail "Marmota Office on WebDAV: $(grep -c '^WRONG' "$artifacts/office-dav.txt") results are wrong (office-dav.txt)"
fi
pass "Marmota Office on WebDAV (Apache, Nextcloud): saving, Save As, a failed save, shares and versions (office-dav.txt)"
