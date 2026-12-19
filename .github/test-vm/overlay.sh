#!/usr/bin/env bash
# Runs in the derived layer of overlay.Containerfile: installs the branch's
# system/ files (as build/30-system.sh does, without the rest of that step)
# and the optional parts that change in the stages of the school server
# (build/87-server.sh, build/85-netdrives.sh for the sign-in of Meine
# Dateien at the school server, build/86-classroom.sh for the teacher
# permission and power of stage S5). Files deleted on the branch stay in the image: the
# full image build is the final proof.
set -euo pipefail
cd /ctx/system
find . -mindepth 1 -type d | while IFS= read -r path; do
    [ -d "/${path#./}" ] || install -d -m 0755 "/${path#./}"
done
find . -type f | while IFS= read -r path; do
    case "$path" in
        ./usr/bin/* | ./usr/libexec/*) mode=0755 ;;
        *) mode=0644 ;;
    esac
    install -m "$mode" "$path" "/${path#./}"
done
find . -type l -exec cp -P {} /{} \;
bash /ctx/build/85-netdrives.sh
bash /ctx/build/86-classroom.sh
bash /ctx/build/87-server.sh
