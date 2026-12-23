#!/usr/bin/env bash
# office-dav-test.sh with a preview of Marmota Office (office-preview.sh). Run by
# .github/workflows/test-server.yml (input "script").
#
#   office-preview-dav-test.sh IMAGE WORKDIR
GOLDFISH_PREVIEW=1 exec "$(dirname "$0")/office-dav-test.sh" "$@"
