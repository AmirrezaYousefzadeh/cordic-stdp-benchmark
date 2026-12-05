#!/usr/bin/env bash
# tb/run_mult.sh: the squaring units of specs/mult_units.md (M1 CORDIC square, M2 sequential, M3 combinational).
# Tests the golden model on every input code, regenerates the RTL, the vectors and the manifest from it, simulates
# every unit bit-exact against its vectors through its handshake (Icarus Verilog), lints it (Verilator), and fails
# on any mismatch.
#
#   tb/run_mult.sh            model self-test + generate + simulate; writes results/rtl_mult/VERIFY.md, verify.json
#                             and model_selftest.json
#   tb/run_mult.sh --quick    the same with the model self-test for F = 16 on every 61st code only
#
# Light: about four minutes on one core (measured 3 min 48 s), one process at a time, under 1 GB. Tools pinned to the OSS CAD Suite
# 2026-10-24 (flow notes section 1). Exit status 0 only if everything passes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
export PATH="/media/hardware_design_tools/oss-cad-suite-2026-10-24/bin:$PATH"

mkdir -p "$ROOT/results/rtl_mult"
if [[ "${1:-}" == "--quick" ]]; then
    "$PY" -I "$ROOT/model/mult_units.py" --quick --json "$ROOT/results/rtl_mult/model_selftest.json"
else
    "$PY" -I "$ROOT/model/mult_units.py" --json "$ROOT/results/rtl_mult/model_selftest.json"
fi
"$PY" -I "$ROOT/rtl/gen_mult.py"
"$PY" -I "$ROOT/rtl/gen_mult.py" --sim
echo "run_mult: all checks passed"
