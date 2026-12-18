#!/usr/bin/env bash
# Optional part "school server" (roles, pairing, inventory; later settings,
# caches, accounts), self-contained in server/ (see server/install.sh, also
# for how to leave it out).
set -euo pipefail
bash /ctx/server/install.sh /ctx/server
