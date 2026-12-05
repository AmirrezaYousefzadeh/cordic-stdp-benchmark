#!/usr/bin/env bash
# Submit the units of a manifest to the job queue, in LANES queue jobs that each run their units one after the other
# (so at most LANES units run at once, 2 threads each). Entries marked probe_only are left out.
# Usage: submit_manifest.sh <manifest.json> --tag <tag> [--lanes N (default 6)] [--only REGEX] [--dry-run]
# Work: flow/runs/<tag>/, results: results/hw/<tag>/; a tag belongs to one manifest (flow/run_unit.sh refuses another).
# Job names: cordic_hw_<tag>_<time of submission>_l<k> (unique per submission; printed at the end with the command
# that waits for them). Declared per lane: 2 threads, 4 GB, MIN_PER_UNIT (default 10) minutes per unit
# (measured: flow/README.md). Never uses --high. A unit whose hardening is already accepted for identical inputs is
# not hardened again (stamp), so the command can be repeated after a failure.
# Afterwards: wait for the lanes (the printed command), then flow/collect.py --tag <tag> --manifest <manifest.json>
# Do not submit a tag while lanes of an earlier submission of the same tag are still running: two jobs must never
# work in one unit directory (the script refuses when it finds such lanes in the queue).
set -euo pipefail
[[ $# -ge 3 ]] || { sed -n '4p' "$0"; exit 2; }
F="$(cd "$(dirname "$0")" && pwd)"
MAN="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; shift
LANES=6; ONLY='.*'; TAG=""; DRY=0
while [[ $# -gt 0 ]]; do case "$1" in
  --lanes) LANES="$2"; shift 2 ;; --only) ONLY="$2"; shift 2 ;; --tag) TAG="$2"; shift 2 ;; --dry-run) DRY=1; shift ;;
  *) echo "unknown argument $1"; exit 2 ;; esac; done
[[ "$TAG" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "give --tag <tag> (letters, digits, _ . -)"; exit 2; }
export TAG; unset RUNS RESULTS
source "$F/env.sh"
if [[ -s "$RUNS/MANIFEST" && "$(cat "$RUNS/MANIFEST")" != "$MAN" ]]; then
  echo "tag $TAG belongs to $(cat "$RUNS/MANIFEST"), not to $MAN: use another --tag"; exit 2
fi
if jobq status | grep -E "^(RUNNING|PENDING) +[^ ]*/cordic_hw_${TAG}_" > /dev/null; then
  echo "jobs of tag $TAG are still in the queue (jobq status): wait for them or cancel them first"; [[ $DRY -eq 1 ]] || exit 2
fi
SUB="$(date +%H%M%S)"; NAMES=()
mapfile -t MODS < <("$PY" "$F/unitinfo.py" --list --manifest "$MAN" | grep -E "$ONLY" || true)
[[ ${#MODS[@]} -gt 0 ]] || { echo "no module of $MAN matches '$ONLY'"; exit 1; }
(( LANES > ${#MODS[@]} )) && LANES=${#MODS[@]}
for (( k = 0; k < LANES; k++ )); do
  lane=()
  for (( i = k; i < ${#MODS[@]}; i += LANES )); do lane+=("${MODS[i]}"); done
  minutes=$(( ${#lane[@]} * ${MIN_PER_UNIT:-10} + 5 ))
  echo "lane $k: ${#lane[@]} units, ${minutes} min declared: ${lane[*]}"
  [[ $DRY -eq 1 ]] || ( cd "$ROOT" && jobq add --name "cordic_hw_${TAG}_${SUB}_l$k" --threads 2 --mem 4 --time "${minutes}m" -- \
                        "'$F/run_lane.sh' '$MAN' '$TAG' ${lane[*]}" )
  NAMES+=("cordic_hw_${TAG}_${SUB}_l$k")
done
echo "wait with: for j in ${NAMES[*]}; do jobq wait \$j; done"
echo "${#MODS[@]} units in $LANES lanes; logs flow/runs/$TAG/<module>.log; then: flow/collect.py --tag $TAG --manifest $MAN"
