#!/usr/bin/env bash
# classroom-picture-test.sh with a preview of Marmota Office
# (office-preview.sh). Run by .github/workflows/test-server.yml (input
# "script").
#
#   office-preview-classroom-test.sh IMAGE WORKDIR
GOLDFISH_PREVIEW=1 exec "$(dirname "$0")/classroom-picture-test.sh" "$@"
