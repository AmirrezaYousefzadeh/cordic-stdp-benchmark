#!/usr/bin/env bash
# One unit through the whole pipeline: pinned versions checked, RTL run of the testbench (flow/tbcheck.sh), hardening
# (flow/harden_unit.sh), gate-level verification and power measurement (flow/measure_unit.sh), summary with the
# checklist (flow/summarize.py -> results/hw/<tag>/<module>/summary.json).
# Usage: run_unit.sh <module> <manifest.json> --tag <tag>
# The tag names the unit set: work in flow/runs/<tag>/<module>, results in results/hw/<tag>/. A tag belongs to one
# manifest file (recorded in flow/runs/<tag>/MANIFEST); a second manifest under the same tag is refused, because the
# sets reuse module names. Run it through the job queue (flow/submit_manifest.sh does), e.g.
#   jobq add --name cordic_hw_<tag>_<module> --threads 2 --mem 4 --time 20m -- flow/run_unit.sh <module> <manifest> --tag <tag>
# Environment: UTILS (utilisation ladder), OPS and IDLE_CYCLES (window sizes), FORCE=1 (harden again).
# Exit status 0 only when every step and every checklist row passed.
set -Eeuo pipefail
trap 'echo "run_unit: stopped at line $LINENO: $BASH_COMMAND"' ERR
[[ $# -eq 4 && "$3" == "--tag" && "$4" =~ ^[A-Za-z0-9_.-]+$ ]] || { sed -n '5p' "$0"; exit 2; }
MODULE="$1"; export TAG="$4"
export MANIFEST="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
unset RUNS RESULTS
source "$(dirname "$0")/env.sh"
export MANIFEST TAG
W="$RUNS/$MODULE"; mkdir -p "$W" "$RESULTS"
if [[ -s "$RUNS/MANIFEST" ]]; then
  [[ "$(cat "$RUNS/MANIFEST")" == "$MANIFEST" ]] ||
    { echo "run_unit: tag $TAG belongs to $(cat "$RUNS/MANIFEST"), not to $MANIFEST: use another --tag"; exit 2; }
else
  echo "$MANIFEST" > "$RUNS/MANIFEST"
fi
rm -rf "${RESULTS:?}/${MODULE:?}"          # no summary of an earlier attempt may survive a run that fails
T0=$(date +%s)
echo "==== $MODULE  ($(date '+%F %H:%M:%S'))  tag $TAG  manifest $MANIFEST  work $W"
check_versions "$W/versions.json"
"$PY" - "$W/job.json" <<'PY'
import glob, json, os, sys
jid = os.environ.get("JOBQ_ID")
job = {"jobq_id": jid, "threads": os.environ.get("JOBQ_THREADS"), "tag": os.environ.get("TAG")}
if jid:
    q = os.path.dirname(os.path.realpath("/usr/local/bin/jobq"))
    for f in glob.glob(f"{q}/running/{jid}.json") + glob.glob(f"{q}/done/{jid}.json"):
        d = json.load(open(f))
        job.update(jobq_name=d.get("name"), threads=d.get("threads"), mem_gb=d.get("mem"), time_h=d.get("time_h"))
json.dump(job, open(sys.argv[1], "w"), indent=1)
PY
"$FLOW/tbcheck.sh" "$MODULE" "$W/tb"
"$FLOW/harden_unit.sh" "$MODULE" "$W/harden"
"$FLOW/measure_unit.sh" "$MODULE" "$W/harden" "$W/tb" "$W/measure"
status=0
"$PY" "$FLOW/summarize.py" "$MODULE" "$W" "$RESULTS" --manifest "$MANIFEST" --tag "$TAG" || status=$?
echo "==== $MODULE: $([[ $status -eq 0 ]] && echo done || echo "CHECKLIST FAILED") in $(( $(date +%s) - T0 )) s"
exit $status
