#!/usr/bin/env bash
# Start Tiga only if it is not running. Used by the "Tiga" scheduled task (autostart.ps1); safe to run by hand.
# Stays in the foreground while Tiga runs. Output goes to ~/.local/state/tiga/tiga.log (the last run is kept as .1).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
port="${TIGA_CHECK_PORT:-8000}"
state="${XDG_STATE_HOME:-$HOME/.local/state}/tiga"
mkdir -p "$state"

# Two starts at once (sign-in and the five-minute check) must not become two Tigas: that could send a mail twice.
exec 9>"$state/start.lock"
flock -n 9 || exit 0

# Busy is not off: ask whether anything holds the port, not whether it answers quickly.
if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then
  exit 0
fi

# Small improvements are merged on GitHub while Tiga runs (tiga/goahead.py) and come into use here, at the next start. Only
# those: a plain fast-forward of a clean main in which every merge is the Dev bot's. Offline or in doubt, start what is here.
catch_up() {
  cd "$root" || return 0
  [[ "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)" == main && -z "$(git status --porcelain 2>/dev/null)" ]] || return 0
  timeout 20 git fetch -q origin main 2>/dev/null || return 0
  if git log --first-parent --format=%s HEAD..origin/main | grep -qvE '^Merge pull request #[0-9]+ from [^/ ]+/tiga/dev-'; then return 0; fi
  git merge -q --ff-only origin/main 2>/dev/null || return 0
}
(catch_up)

[[ -f "$state/tiga.log" ]] && mv -f "$state/tiga.log" "$state/tiga.log.1"
echo "$(date '+%F %T') starting Tiga" >"$state/tiga.log"
"${TIGA_START:-$root/start_dev.sh}" >>"$state/tiga.log" 2>&1 9>&-
