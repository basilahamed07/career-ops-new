#!/usr/bin/env bash
# Run the daily flow for every kit listed in ~/.config/job-finder-web/users.json (this kit only if there is no users file).
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
USERS="${JOBFINDER_USERS:-$HOME/.config/job-finder-web/users.json}"
kits=""
if [ -f "$USERS" ]; then
  kits="$(python3 -c '
import json, sys
try:
    d = json.load(open(sys.argv[1]))
    seen = []
    for u in d.get("users", {}).values():
        k = u.get("kit_dir")
        if k and k not in seen:
            seen.append(k)
    print("\n".join(seen))
except Exception:
    pass
' "$USERS")"
fi
[ -n "$kits" ] || kits="$HERE"
failed=0
while IFS= read -r kit; do
  [ -n "$kit" ] || continue
  echo "== daily run: $kit"
  bash "$kit/scripts/run_daily.sh" || { echo "!! failed: $kit"; failed=1; }
done <<< "$kits"
exit $failed
