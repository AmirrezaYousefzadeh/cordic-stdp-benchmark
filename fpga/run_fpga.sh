#!/usr/bin/env bash
# FPGA resource count of every unit of the paper (Vivado 2026.1, out-of-context synthesis, part xc7s50csga324-1: a
# 7-series device with the same logic fabric as the Zynq-7000, Artix-7, Kintex-7 and Virtex-7 parts of the surveyed
# works), one fresh Vivado process per unit and mode, P processes at a time, then the functional check of every
# netlist (fpga/verify_fpga.py). Run it through the job queue, e.g.
#   jobq add --name cordic_fpga2 --threads 6 --mem 12 --time 60m -- fpga/run_fpga.sh
# Environment: P (parallel Vivado processes, default 3), ONLY (regex on module names), PART.
# Results: results/fpga/<module>.<mode>.{util.rpt,cells,funcsim.v,log}; results/fpga/VERIFY.md; then
#   python -I fpga/collect_fpga.py
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PART="${PART:-xc7s50csga324-1}"; P="${P:-3}"; ONLY="${ONLY:-.}"
OUT="$ROOT/results/fpga"
mkdir -p "$OUT"
"$ROOT/.venv/bin/python" -I - "$ROOT" > "$OUT/units.list" <<'PY'
import json, os, sys
root = sys.argv[1]
big = []
for man in ("rtl/gen2r/manifest.json", "rtl/gen2/manifest.json", "rtl/gen_mult/manifest.json"):
    for e in json.load(open(os.path.join(root, man)))["modules"]:
        line = "%s %s" % (e["name"], os.path.join(root, e["file"]))
        if e.get("probe_only"):
            big.append(line)                     # the 15-bit table last: it is the slowest
        else:
            print(line)
for line in big:
    print(line)
PY
set +u; source /media/hardware_design_tools/Xilinx/settings_vivado.sh; set -u
export OUT PART ROOT
one() {   # <top> <file> <mode>
  local name="$1" file="$2" mode="$3"
  [[ -s "$OUT/$name.$mode.cells" && -s "$OUT/$name.$mode.funcsim.v" ]] && return 0
  local tmp; tmp="$(mktemp -d)"
  ( cd "$tmp" && vivado -mode batch -nojournal -nolog -source "$ROOT/fpga/synth_one.tcl" \
      -tclargs "$name" "$file" "$OUT" "$PART" "$mode" > "$OUT/$name.$mode.log" 2>&1 ) \
    && echo "$(date +%T) $name $mode: done" || echo "$(date +%T) $name $mode: FAILED (see $OUT/$name.$mode.log)"
  rm -rf "$tmp"
}
export -f one
grep -E "^(\S*${ONLY}\S*) " "$OUT/units.list" | while read -r n f; do echo "$n $f logic"; echo "$n $f hard"; done \
  | xargs -P "$P" -n 3 bash -c 'one "$0" "$1" "$2"'
"$ROOT/.venv/bin/python" -I "$ROOT/fpga/verify_fpga.py"
