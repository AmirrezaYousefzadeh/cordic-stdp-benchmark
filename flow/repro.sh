#!/usr/bin/env bash
# Reproducibility check (sky130 notes 11 and the last row of the checklist): harden and measure one unit a second
# time, from nothing, in a work root whose path has the same length as the first one (flow/runs/<tag> -> flow/rep1/<tag>; OpenROAD
# breaks some ties by heap address, which the lengths of the paths move), with the same PYTHONHASHSEED, and compare
# every number of the two summaries and the layout files themselves.
# Usage: repro.sh <module> <manifest.json> --tag <tag>    Run it through the job queue, after the unit's first run:
#   jobq add --name cordic_hw_repro_<module> --threads 2 --mem 4 --time 20m -- flow/repro.sh <module> <manifest> --tag <tag>
# Writes results/hw/repro.json and results/hw/REPRO.md; exit status 0 when everything is identical.
set -euo pipefail
[[ $# -ge 1 ]] || { sed -n '6p' "$0"; exit 2; }
F="$(cd "$(dirname "$0")" && pwd)"
[[ $# -eq 4 && "$3" == "--tag" ]] || { sed -n '6p' "$0"; exit 2; }
MODULE="$1"; MAN="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"; export TAG="$4" MANIFEST="$MAN"
unset RUNS RESULTS
source "$F/env.sh"
A_RUNS="$RUNS"; A_RES="$RESULTS"; B_RUNS="$FLOW/rep1/$TAG"; B_RES="$FLOW/rep1/$TAG/_results"; mkdir -p "$B_RUNS"
[[ ${#A_RUNS} -eq ${#B_RUNS} ]] || { echo "repro: $A_RUNS and $B_RUNS differ in length"; exit 2; }
[[ -s "$A_RES/$MODULE/summary.json" ]] || { echo "repro: no first result $A_RES/$MODULE/summary.json"; exit 1; }
status=0
( export FORCE=1 TAG MANIFEST RUNS="$B_RUNS" RESULTS="$B_RES"; export THREADS="${JOBQ_THREADS:-2}"
  W="$B_RUNS/$MODULE"; mkdir -p "$W" "$B_RES"; cp "$A_RUNS/$MODULE/job.json" "$W/job.json"
  source "$F/env.sh"; check_versions "$W/versions.json"
  "$F/tbcheck.sh" "$MODULE" "$W/tb" && "$F/harden_unit.sh" "$MODULE" "$W/harden" &&
  "$F/measure_unit.sh" "$MODULE" "$W/harden" "$W/tb" "$W/measure" &&
  "$PY" "$F/summarize.py" "$MODULE" "$W" "$B_RES" --manifest "$MAN" --tag "$TAG" ) > "$B_RUNS/$MODULE.log" 2>&1 || status=$?
"$PY" - "$MODULE" "$A_RUNS" "$B_RUNS" "$A_RES" "$B_RES" "$status" <<'PY'
import hashlib, json, os, re, sys
mod, ar, br, ares, bres, status = sys.argv[1:]
a, b = (json.load(open(f"{r}/{mod}/summary.json")) for r in (ares, bres))
def strip(o):                       # leave out what is expected to differ: run times, the job, paths of the work root
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k not in ("run", "seconds", "harden_seconds", "measure_seconds",
                "gls_seconds", "minutes", "librelane_peak_rss_gb", "checklist", "checklist_open", "stamp", "log", "versions")}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o
diffs = []
def walk(x, y, path):
    if isinstance(x, dict) and isinstance(y, dict):
        for k in sorted(set(x) | set(y)):
            walk(x.get(k), y.get(k), f"{path}.{k}")
    elif x != y:
        diffs.append(f"{path}: {x!r} vs {y!r}")
walk(strip(a), strip(b), "")
def digest(path):
    text = open(path, errors="replace").read()
    text = "\n".join(l for l in text.splitlines() if not re.match(r"\s*(\*DATE|\(DATE|# Created|\*PROGRAM|\*VERSION)", l))
    return hashlib.sha256(text.replace(br, ar).encode()).hexdigest()[:16]
files = {}
for rel in (f"harden/runs/accepted/final/nl/{mod}.nl.v", f"harden/runs/accepted/final/def/{mod}.def",
            f"harden/runs/accepted/final/spef/nom/{mod}.nom.spef",
            f"harden/runs/accepted/final/sdf/nom_tt_025C_1v80/{mod}__nom_tt_025C_1v80.sdf",
            "measure/toggles_active.tsv", "measure/toggles_idle.tsv", "measure/sta_active/power_vcd.rpt"):
    da, db = digest(f"{ar}/{mod}/{rel}"), digest(f"{br}/{mod}/{rel}")
    files[rel] = {"first": da, "second": db, "identical": da == db}
    if da != db:
        diffs.append(f"file {rel} differs")
ok = not diffs and status == "0"
e, t = a["energy"], a["timing"]
verdict = ("hardened and measured twice (work roots %s and %s, PYTHONHASHSEED %s): %s" % (
    os.path.basename(ar), os.path.basename(br), a["hardening"]["pythonhashseed"],
    "every number of the summary and the netlist, DEF, SPEF, SDF, toggle counts and power report are identical"
    if ok else "%d differences" % len(diffs)))
json.dump({"module": mod, "identical": ok, "verdict": verdict, "differences": diffs[:50], "files": files,
           "second_run_exit_status": int(status),
           "numbers": {"E_dyn_per_op_pJ": [a["energy"]["E_dyn_per_op_pJ"], b["energy"]["E_dyn_per_op_pJ"]],
                       "cell_area_um2": [a["area"]["cell_area_um2"], b["area"]["cell_area_um2"]],
                       "worst_hold_ns": [a["timing"]["worst_hold_ns"], b["timing"]["worst_hold_ns"]],
                       "worst_setup_ns": [a["timing"]["worst_setup_ns"], b["timing"]["worst_setup_ns"]],
                       "P_leak_nW": [a["energy"]["P_leak_nW"], b["energy"]["P_leak_nW"]]}},
          open(f"{ares}/repro.json", "w"), indent=1)
b2 = b["energy"]
L = ["# Reproducibility of a hardening and its measurement", "",
     f"`{mod}`: {verdict}.", "",
     "| quantity | first run | second run |", "|---|---|---|",
     f"| E_dyn per operation (pJ) | {e['E_dyn_per_op_pJ']!r} | {b2['E_dyn_per_op_pJ']!r} |",
     f"| idle dynamic power (µW) | {e['P_idle_dyn_uW']!r} | {b2['P_idle_dyn_uW']!r} |",
     f"| leakage (nW) | {e['P_leak_nW']!r} | {b2['P_leak_nW']!r} |",
     f"| cell area (µm²) | {a['area']['cell_area_um2']!r} | {b['area']['cell_area_um2']!r} |",
     f"| worst setup slack, 9 corners (ns) | {t['worst_setup_ns']!r} | {b['timing']['worst_setup_ns']!r} |",
     f"| worst hold slack, 9 corners (ns) | {t['worst_hold_ns']!r} | {b['timing']['worst_hold_ns']!r} |",
     f"| minimum period at tt (ns) | {t['min_period_tt_ns']!r} | {b['timing']['min_period_tt_ns']!r} |", "",
     "Files compared without their date lines: " + ", ".join(f"`{os.path.basename(k)}` {'identical' if v['identical'] else '**different**'}" for k, v in files.items()) + ".",
     "", "Made by `flow/repro.sh` (sky130 notes 11: same PYTHONHASHSEED and work roots of the same path length)."]
if diffs:
    L += ["", "Differences:"] + ["- " + d for d in diffs[:30]]
open(f"{ares}/REPRO.md", "w").write("\n".join(L) + "\n")
print("repro:", verdict)
sys.exit(0 if ok else 1)
PY
