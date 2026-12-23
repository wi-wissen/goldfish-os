#!/usr/bin/env bash
# Microsoft-compatible replacement fonts (SPEC "Fonts"). Documents keep their
# line and page breaks because each replacement has the metrics of the font it
# stands in for. No Microsoft font files are part of the image.
#
#   Arial, Times New Roman, Courier New -> Liberation Sans, Serif, Mono
#   Arial Narrow                        -> Liberation Sans Narrow
#   Calibri                             -> Carlito
#   Cambria                             -> Caladea
#   Aptos                               -> Intos
#
# Fedora's 30-metric-aliases.conf maps all but Aptos; Goldfish's own rule
# (system/usr/share/fontconfig/conf.avail/30-goldfish-aptos-intos.conf) maps
# Aptos. Marmota Office, a Flatpak, brings the same replacements itself.
set -euo pipefail

dnf5 install -y \
    liberation-sans-fonts liberation-serif-fonts liberation-mono-fonts \
    liberation-narrow-fonts google-carlito-fonts google-crosextra-caladea-fonts

# Intos, pinned to a commit of https://github.com/muglug/intos. The fonts are
# stored with Git LFS there, so they are fetched from GitHub's LFS media host.
# Each file is checked against build/intos.sha256. To update: pick a newer
# commit, and put the checksums of its files (the "oid sha256:" lines of the
# LFS pointers in fonts/, and sha256sum of LICENSE.txt) into intos.sha256.
intos_commit=fef9315c14da9e4b23b4c3cac8e718998d4e4736
download=/tmp/intos
rm -rf "$download"
grep -v '^#' /ctx/build/intos.sha256 > /tmp/intos.sha256
while read -r _ file; do
    case "$file" in
        fonts/*) url="https://media.githubusercontent.com/media/muglug/intos/${intos_commit}/${file}" ;;
        *) url="https://raw.githubusercontent.com/muglug/intos/${intos_commit}/${file}" ;;
    esac
    curl --fail --silent --show-error --location --proto =https --proto-redir =https --retry 3 --create-dirs \
        --output "${download}/${file}" "$url"
done < /tmp/intos.sha256
(cd "$download" && sha256sum --check --strict /tmp/intos.sha256)

install -d -m 0755 /usr/share/fonts/intos /usr/share/licenses/intos
install -m 0644 "$download"/fonts/*.ttf /usr/share/fonts/intos/
install -m 0644 "$download/LICENSE.txt" /usr/share/licenses/intos/LICENSE.txt
rm -rf "$download" /tmp/intos.sha256

# Enable the Aptos -> Intos rule (installed from system/ by build/30-system.sh).
ln -sfn /usr/share/fontconfig/conf.avail/30-goldfish-aptos-intos.conf /etc/fonts/conf.d/30-goldfish-aptos-intos.conf

# Fedora keeps the system font cache in the image (/usr/lib/fontconfig/cache).
fc-cache --system-only --force

# Check every replacement as the SPEC's table lists it.
failed=0
while IFS='|' read -r font expected; do
    got=$(fc-match --format '%{family[0]}' "$font")
    if [ "$got" = "$expected" ]; then
        echo "fc-match '${font}': ${got}"
    else
        echo "fc-match '${font}' gives '${got}', expected '${expected}'." >&2
        failed=1
    fi
done <<'EOF'
Arial|Liberation Sans
Times New Roman|Liberation Serif
Courier New|Liberation Mono
Arial Narrow|Liberation Sans Narrow
Calibri|Carlito
Cambria|Caladea
Aptos|Intos
Aptos Display|Intos Display
Aptos Narrow|Intos Narrow
Aptos Serif|Intos Serif
EOF
[ "$failed" -eq 0 ]

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
