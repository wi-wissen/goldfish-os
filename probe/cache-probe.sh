#!/usr/bin/env bash
# TEMPORARY probe for stage S3 (never merged): does nginx proxy_cache in
# front of Flathub and FlatPark work for flatpak, and how does flatpak
# trust the cache's certificate?
set -uo pipefail
out=${1:-/tmp/probe}
mkdir -p "$out"
exec > >(tee "$out/probe.log") 2>&1
NGINX=docker.io/library/nginx:1.30.9-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce
step() { echo; echo "######## $*"; }
log_mark() { sudo podman logs gfcache 2>/dev/null | wc -l; }
log_since() { sudo podman logs gfcache 2>/dev/null | tail -n +"$(( $1 + 1 ))"; }

step "tools"
sudo apt-get update -q > /dev/null; sudo apt-get install -y -q flatpak ostree > /dev/null
flatpak --version; ostree --version | head -2; curl --version | head -1
sudo podman pull -q "$NGINX"

step "origin behaviour: redirects and headers"
for u in https://dl.flathub.org/repo/summary.idx https://dl.flathub.org/repo/config https://dl.flatpark.org/summary.idx https://dl.flatpark.org/summary https://dl.flatpark.org/config https://dl.flatpark.org/app.concat.editor.flatpakref; do
  echo "== $u"; curl -sS -o /dev/null -D - "$u" | grep -iE '^(HTTP|location|cache-control|content-length|server|via|x-cache)' ; done

step "certificate (self-signed, CA:FALSE, SAN localhost)"
sudo mkdir -p /srv/gf/tls /srv/gf/cache
sudo openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3 -subj "/CN=probe-cache (Goldfish OS cache)" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" -addext "basicConstraints=critical,CA:FALSE" -addext "extendedKeyUsage=serverAuth" \
  -keyout /srv/gf/tls/cache.key -out /srv/gf/tls/cache.crt 2> /dev/null
sudo chown -R 101:101 /srv/gf/cache; sudo chmod 0644 /srv/gf/tls/cache.key
resolver=$(awk '/^nameserver/ {print $2; exit}' /etc/resolv.conf)
sed -e "s|@RESOLVER@|$resolver|; s|@MAX_SIZE@|20g|; s|@ORIGIN_FLATHUB@|https://dl.flathub.org/repo/|g; s|@ORIGIN_FLATPARK@|https://dl.flatpark.org/|g; s|^ *listen \[::\]:47111 ssl;||" nginx.conf | sudo tee /srv/gf/nginx.conf > /dev/null
sudo podman run -d --name gfcache --network host --user 101:101 -v /srv/gf/nginx.conf:/etc/nginx/nginx.conf:ro \
  -v /srv/gf/tls:/tls:ro -v /srv/gf/cache:/var/cache/nginx/apps "$NGINX" nginx -g 'daemon off;'
sleep 3; sudo podman logs gfcache | tail -5
curl -sS --cacert /srv/gf/tls/cache.crt https://localhost:47111/status

key_flathub=$(curl -sS https://dl.flathub.org/repo/flathub.flatpakrepo | sed -n 's/^GPGKey=//p')
echo "$key_flathub" | base64 -d > /tmp/flathub.gpg
sed -n 's/^GPGKey=//p' ../config/flatpakrefs/app.concat.editor.flatpakref | base64 -d > /tmp/flatpark.gpg
curl -sS -o /tmp/flathub.flatpakrepo https://dl.flathub.org/repo/flathub.flatpakrepo

step "A: device 1 (system installation) first reads the origin, then switches to the cache (spec: tls-ca-path)"
sudo flatpak remote-add --system flathub /tmp/flathub.flatpakrepo
sudo flatpak remote-ls --system flathub --columns=application | grep -c . 
sudo flatpak remote-modify --system --url=https://localhost:47111/flathub/ flathub
sudo ostree config --repo=/var/lib/flatpak/repo set 'remote "flathub".tls-ca-path' /srv/gf/tls/cache.crt
sudo cat /var/lib/flatpak/repo/config
m=$(log_mark)
sudo flatpak install --system -y --noninteractive --no-deps flathub org.gnome.Calculator; echo "A install exit: $?"
log_since "$m"

step "control: Concat from the origin directly (no cache), system installation 2"
sudo mkdir -p /srv/ctl && sudo env FLATPAK_SYSTEM_DIR=/srv/ctl flatpak remote-add --system --gpg-import=/tmp/flatpark.gpg flatpark https://dl.flatpark.org/
sudo env FLATPAK_SYSTEM_DIR=/srv/ctl flatpak -v install --system -y --noninteractive --no-deps flatpark app.concat.editor 2>&1 | grep -v "^F: \|Receiving" | tail -25; echo "control exit: ${PIPESTATUS[0]}"

sudo env FLATPAK_SYSTEM_DIR=/srv/ctl flatpak remote-info --system flatpark app.concat.editor
sudo env FLATPAK_SYSTEM_DIR=/srv/ctl flatpak remote-info --system -m flatpark app.concat.editor
sudo env FLATPAK_SYSTEM_DIR=/srv/ctl flatpak remote-ls --system flatpark
curl -sS -o /dev/null -D - https://github.com/flatpark/prebuilt/releases/download/noto-fonts-v1/noto-fonts-noto-fonts-v1-noarch.tar.xz | grep -iE '^(HTTP|location)'

step "B: the cache's certificate in the system trust store"
sudo cp /srv/gf/tls/cache.crt /usr/local/share/ca-certificates/goldfish-probe-cache.crt && sudo update-ca-certificates > /dev/null
m=$(log_mark)
sudo flatpak install --system -y --noninteractive --no-deps flathub org.gnome.Calculator; echo "B install exit: $?"
log_since "$m"
sudo flatpak remote-add --system --gpg-import=/tmp/flatpark.gpg flatpark https://localhost:47111/flatpark/
m=$(log_mark)
sudo flatpak -v install --system -y --noninteractive --no-deps flatpark app.concat.editor 2>&1 | grep -v "^F: \\|Receiving" | tail -25; echo "B flatpark install exit: ${PIPESTATUS[0]}"
log_since "$m"
sudo flatpak remotes --system --show-details
sudo flatpak list --system --app

step "B2: the same without tls-ca-path (system store only)"
sudo ostree config --repo=/var/lib/flatpak/repo unset 'remote "flathub".tls-ca-path'
sudo flatpak uninstall --system -y --noninteractive org.gnome.Calculator
m=$(log_mark)
sudo flatpak install --system -y --noninteractive --no-deps flathub org.gnome.Calculator; echo "B2 install exit: $?"
log_since "$m" | awk '{print $3, $5, $6}' | sort | uniq -c | sort -rn | head

step "C: device 2 (user dev2) without internet, only the cache"
sudo useradd -m dev2
sudo iptables -I OUTPUT -m owner --uid-owner dev2 ! -o lo -j REJECT
sudo iptables -I OUTPUT -m owner --uid-owner dev2 -o lo -j ACCEPT
sudo -u dev2 curl -sS -m 10 -o /dev/null https://dl.flathub.org/repo/config && echo "dev2 HAS internet (bad)" || echo "dev2 has no internet (good)"
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user remote-add --gpg-import=/tmp/flathub.gpg flathub https://localhost:47111/flathub/; echo "remote-add: $?"
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user remote-modify --url=https://localhost:47111/flathub/ flathub
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user remotes --show-details
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user remote-add --gpg-import=/tmp/flatpark.gpg flatpark https://localhost:47111/flatpark/
m=$(log_mark)
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user install -y --noninteractive --no-deps flathub org.gnome.Calculator; echo "C flathub exit: $?"
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user install -y --noninteractive --no-deps flatpark app.concat.editor; echo "C flatpark exit: $?"
log_since "$m" > "$out/dev2-requests.log"
echo "dev2's requests by cache status:"; awk '{for(i=1;i<=NF;i++) if ($i ~ /^cache=/) print $i}' "$out/dev2-requests.log" | sort | uniq -c
echo "dev2's requests that were not HIT (excluding summaries/refs/config):"
grep -vE 'cache=HIT' "$out/dev2-requests.log" | grep -vE '/(summary|summary\.sig|summary\.idx|summary\.idx\.sig|config|refs/[^ ]*) ' | head -20
sudo iptables -L OUTPUT -v -n | head -6
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user list --app --columns=application,origin,active

step "D: tampered summary signature is refused"
sudo podman exec gfcache sh -c 'ls /var/cache/nginx/apps | head -3'
sudo -u dev2 -H env -u SUDO_USER -u SUDO_UID -u SUDO_GID -u SUDO_COMMAND flatpak --user remote-modify --url=https://localhost:47111/flathub-bogus/ flathub 2> /dev/null
echo "(skipped: no tamper endpoint)"

step "nginx log summary"
sudo podman logs gfcache 2>&1 | awk '{for(i=1;i<=NF;i++) if ($i ~ /^cache=/) print $i}' | sort | uniq -c
sudo podman logs gfcache 2>&1 | grep -E '" (3[0-9][0-9]|4[0-9][0-9]|5[0-9][0-9]) ' | head -20
sudo podman logs gfcache 2>&1 | grep -iE 'flatpark' | awk '{print $NF, $(NF-1)}' | sort | uniq -c | head
sudo podman logs gfcache > "$out/nginx.log" 2>&1
sudo du -sh /srv/gf/cache
echo PROBE DONE
