# shellcheck shell=bash disable=SC2034 # sourced: preview_command is for the tests
# A preview of Marmota Office for the VM tests, before it is on FlatPark:
# preview_command, run as root in a VM with the installed Flatpak, replaces
# the program in it by the preview, as the Flatpak's own apply_extra unpacks
# it. Only with GOLDFISH_PREVIEW=1; the image always installs the Flatpak.
#
# For another preview, change the address and the checksum (from SHA256SUMS
# of the same release).
preview_url=https://github.com/wi-wissen/marmota-office/releases/download/v0.1.5-rc.27/Marmota-Office-0.1.5-rc.27-linux-x64.tar.gz
preview_sha256=7859c1291b205cf98eb7cd55c6ae606a32194afa617abc1fee6d0b537232cba7
preview_command="set -e
cd /var/lib/flatpak/app/net.wi7.MarmotaOffice/current/active/files/extra
curl -sSfL -o /var/tmp/preview.tar.gz '${preview_url}'
echo '${preview_sha256}  /var/tmp/preview.tar.gz' | sha256sum -c
rm -rf marmota-office
mkdir marmota-office
tar --no-same-owner --strip-components=1 -C marmota-office -xzf /var/tmp/preview.tar.gz
rm /var/tmp/preview.tar.gz
test -x marmota-office/marmota"
