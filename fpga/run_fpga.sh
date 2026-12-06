#!/usr/bin/env bash
# FPGA resource count of every unit of the paper (Vivado 2026.1, out-of-context synthesis, part xc7s50csga324-1:
# a 7-series device with the same logic fabric as the Zynq-7000, Artix-7, Kintex-7 and Virtex-7 parts of the
# surveyed works). Run it through the job queue:
#   jobq add --name cordic_fpga --threads 2 --mem 8 --time 90m -- fpga/run_fpga.sh
# Results: results/fpga/<module>.<mode>.{util.rpt,cells}; then: python -I fpga/collect_fpga.py
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PART="${PART:-xc7s50csga324-1}"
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
            big.append(line)
        else:
            print(line)
for line in big:            # the 15-bit table last: it is the slowest
    print(line)
PY
set +u; source /media/hardware_design_tools/Xilinx/settings_vivado.sh; set -u
cd "$OUT"
vivado -mode batch -nojournal -nolog -source "$ROOT/fpga/synth_units.tcl" -tclargs "$OUT/units.list" "$OUT" "$PART" \
  > "$OUT/vivado.log" 2>&1 || { tail -n 30 "$OUT/vivado.log"; exit 1; }
grep -c "^==== " "$OUT/vivado.log" || true
grep "^FAILED" "$OUT/vivado.log" || echo "no failures"
