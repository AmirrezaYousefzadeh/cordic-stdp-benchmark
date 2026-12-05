#!/usr/bin/env bash
# Own sign-off of a routed LibreLane run at all 9 corners (sky130 notes 6.2): {tt_025C_1v80, ss_100C_1v60,
# ff_n40C_1v95} liberties x {nom, min, max} parasitics, with the run's final netlist, SPEF and written SDC
# (final/sdc/<top>.sdc: every variable evaluated, derates included), by flow/tools/hold_sta.tcl. Setup and hold must
# be met at every corner and no SPEF entry may go unmatched. Adapted from flow_notes/validation/flow/sky130_signoff.sh.
# Usage: signoff_unit.sh <run dir>      (flow/tools/harden_ladder.sh calls it as SIGNOFF_CMD)
# Writes <run dir>/signoff/signoff.json. Exit status: 0 when every corner passes, 3 when hold alone fails (the ladder
# then hardens the same utilisation again with a larger hold margin), 1 otherwise.
set -euo pipefail
[[ $# -eq 1 ]] || { sed -n '6p' "$0"; exit 2; }
source "$(dirname "$0")/env.sh"
RUN="$(cd "$1" && pwd)"
TOP=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["DESIGN_NAME"])' "$RUN/resolved.json")
OUT="$RUN/signoff"; mkdir -p "$OUT"
export TOP NETLIST="$RUN/final/nl/$TOP.nl.v" SDC="$RUN/final/sdc/$TOP.sdc" OUT_DIR="$OUT" LIBDIR
export SPEFDIR="$RUN/final/spef" HOLD_TCL="$TOOLS/hold_sta.tcl"
[[ -s "$NETLIST" && -s "$SDC" ]] || { echo "signoff_unit: no final netlist or SDC in $RUN"; exit 1; }
in_librelane bash -c '
  for corner in tt_025C_1v80 ss_100C_1v60 ff_n40C_1v95; do
    for rc in nom min max; do
      LIB_SC="$LIBDIR/sky130_fd_sc_hd__$corner.lib" SPEF="$SPEFDIR/$rc/$TOP.$rc.spef" OUT="$OUT_DIR/${rc}_$corner.json" \
        sta -no_splash -exit "$HOLD_TCL" > "$OUT_DIR/${rc}_$corner.log" 2>&1 || true
    done
  done'
"$PY" - "$OUT" <<'PY'
import glob, json, os, re, sys
out = sys.argv[1]
corners, problems = {}, []
for log in sorted(glob.glob(f"{out}/*_*.log")):
    name = os.path.basename(log)[:-4]
    text = open(log, errors="ignore").read()
    unmatched = len(re.findall(r"spef.*not found", text))
    boxes = sorted(set(re.findall(r"module (\S+) not found\.\s+Creating black box", text)))
    try:
        r = json.load(open(f"{out}/{name}.json"))
    except (OSError, ValueError):
        problems.append(f"{name}: no result (see {log})"); continue
    r["spef_unmatched"] = unmatched
    r["black_boxes"] = boxes
    corners[name] = r
    if r["setup_ws_ns"] < 0: problems.append(f"{name}: setup {r['setup_ws_ns']:.3f} ns")
    if r["hold_ws_ns"] < 0: problems.append(f"{name}: hold {r['hold_ws_ns']:.3f} ns")
    if unmatched: problems.append(f"{name}: {unmatched} unmatched SPEF entries")
if len(corners) != 9 and not problems:
    problems.append(f"{len(corners)} of 9 corners")
summary = {"corners": corners, "pass": not problems, "problems": problems,
           "setup_ws_ns": min((c["setup_ws_ns"] for c in corners.values()), default=None),
           "hold_ws_ns": min((c["hold_ws_ns"] for c in corners.values()), default=None)}
json.dump(summary, open(f"{out}/signoff.json", "w"), indent=1)
print(f"sign-off at {len(corners)} corners: worst setup {summary['setup_ws_ns']} ns, worst hold {summary['hold_ws_ns']} ns"
      + ("" if not problems else "; " + "; ".join(problems[:5])))
# hold alone failed: all 9 corners there, every SPEF entry matched, setup met
hold_only = bool(problems) and len(corners) == 9 and all(re.fullmatch(r"\w+: hold -?[0-9.]+ ns", p) for p in problems)
sys.exit(0 if summary["pass"] else 3 if hold_only else 1)
PY
