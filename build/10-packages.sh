#!/usr/bin/env bash
# Install the RPM packages listed in config/packages.list.
set -euo pipefail

# Drop comments and blank lines; one package name per line remains.
mapfile -t packages < <(sed -e 's/#.*//' -e 's/[[:space:]]//g' /ctx/config/packages.list | grep -v '^$' || true)

if [ "${#packages[@]}" -eq 0 ]; then
    echo "config/packages.list is empty, nothing to install."
    exit 0
fi

dnf5 install -y "${packages[@]}"

# dnf leaves runtime and repository state behind that does not belong in an
# image; bootc container lint warns about it.
rm -rf /run/dnf /var/lib/dnf/repos
