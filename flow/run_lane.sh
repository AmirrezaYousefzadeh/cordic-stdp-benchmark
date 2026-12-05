#!/usr/bin/env bash
# Several units one after the other in one queue job (flow/submit_manifest.sh makes the lanes). A unit that fails
# does not stop the lane; the exit status is 1 when any unit failed.
# Usage: run_lane.sh <manifest.json> <tag> <module> [<module> ...]        Logs: flow/runs/<tag>/<module>.log
set -uo pipefail
[[ $# -ge 3 ]] || { sed -n '4p' "$0"; exit 2; }
F="$(cd "$(dirname "$0")" && pwd)"; MAN="$1"; TAG="$2"; shift 2
mkdir -p "$F/runs/$TAG"
bad=0
for m in "$@"; do
  if "$F/run_unit.sh" "$m" "$MAN" --tag "$TAG" > "$F/runs/$TAG/$m.log" 2>&1; then echo "$(date +%T) $m: done"
  else echo "$(date +%T) $m: FAILED (see $F/runs/$TAG/$m.log): $(grep -E '^summary:|stopped at|NOT VALID|^harden|no utilisation' "$F/runs/$TAG/$m.log" | tail -n 2 | tr '\n' ' ' | cut -c1-260)"; bad=1; fi
done
exit $bad
