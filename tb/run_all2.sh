#!/usr/bin/env bash
# tb/run_all2.sh: regenerate the FINAL unit set of the paper (rtl/gen2, vectors tb/vec2) from the golden models,
# simulate every unit bit-exact against its vectors (Icarus Verilog), lint it (Verilator), and fail on any mismatch.
# The batch-1 set (rtl/gen, tb/vec, results/rtl; tb/run_all.sh) is not touched.
#
#   tb/run_all2.sh            generate + simulate + lint; writes results/rtl2/VERIFY.md and results/rtl2/verify.json
#
# There is no Yosys area probe of this set (skipped on the coordinator's decision of 2026-12-05: the hardened
# numbers replace it). rtl/synth_probe.py still reads rtl/gen only; do not run it for this set.
#
# Light (about one minute, one process at a time). Tools pinned to the OSS CAD Suite 2026-10-24 (flow notes section 1).
# Exit status 0 only if everything passes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
export PATH="/media/hardware_design_tools/oss-cad-suite-2026-10-24/bin:$PATH"

"$PY" -I "$ROOT/rtl/gen_units.py" --set final
"$PY" -I "$ROOT/tb/run_sims.py" --manifest "$ROOT/rtl/gen2/manifest.json" --out "$ROOT/results/rtl2"
echo "run_all2: all checks passed"
