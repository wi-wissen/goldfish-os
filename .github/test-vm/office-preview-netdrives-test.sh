#!/usr/bin/env bash
# netdrives-fast-test.sh with a preview of Marmota Office (office-preview.sh). Run by
# .github/workflows/test-server.yml (input "script").
#
#   office-preview-netdrives-test.sh IMAGE WORKDIR
GOLDFISH_PREVIEW=1 exec "$(dirname "$0")/netdrives-fast-test.sh" "$@"
