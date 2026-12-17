#!/usr/bin/env bash
# Optional part "classroom management" (Klassenraum: see and lock the screens
# of a room), self-contained in classroom/ (see classroom/install.sh, also for
# how to leave it out).
set -euo pipefail
bash /ctx/classroom/install.sh /ctx/classroom
