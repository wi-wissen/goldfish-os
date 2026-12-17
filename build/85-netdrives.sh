#!/usr/bin/env bash
# Optional part "My files" (network drives after signing in), self-contained
# in netdrives/ (see netdrives/install.sh, also for how to leave it out).
set -euo pipefail
bash /ctx/netdrives/install.sh /ctx/netdrives
