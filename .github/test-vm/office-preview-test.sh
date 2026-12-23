#!/usr/bin/env bash
# office-fast-test.sh with a preview of Marmota Office (office-preview.sh):
# check 21 and the pictures for the website, before the version is on
# FlatPark. Run by .github/workflows/test-server.yml (input "script").
#
#   office-preview-test.sh IMAGE WORKDIR
GOLDFISH_PREVIEW=1 exec "$(dirname "$0")/office-fast-test.sh" "$@"
