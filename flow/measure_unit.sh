#!/usr/bin/env bash
# Verify and measure one hardened unit (sky130 notes 7 and 8). Adapted from flow_notes/validation/flow/sky130_measure.sh.
#  1. Icarus gate-level simulation of the routed netlist, typical-corner cell delays annotated from its SDF, with the
#     unit's testbench and the three sequences of flow/stim.py:
#       verify  the exhaustive vectors through the real handshake, bit-exact against the golden model;
#       active  the power window of M back-to-back operations (every output checked), waveform -> toggle counter;
#       idle    the idle window (clock running, no operation, inputs held), waveform -> toggle counter.
#     Any SDF annotation message or any mismatch stops the measurement.
#  2. OpenSTA per-pin power of each window (flow/tools/power_sta.tcl: one propagated clock created before the
#     activities, unannotated inputs at 0, tt 1.8 V 25 C liberty, nominal SPEF), with the checks of the notes: no
#     unmatched SPEF entry, only physical cells as black boxes, no lost activity (flow/tools/check_annotation.py).
#  3. Timing facts at tt (nominal SPEF) and ss (maximum SPEF): unclocked registers, minimum clock period
#     (flow/sta/unit_timing.tcl).
# Usage: measure_unit.sh <module> <harden work dir> <tbcheck work dir> <out dir>
# Needs <harden work dir>/runs/accepted and the RTL run of the same sequences (flow/tbcheck.sh) in <tbcheck work dir>.
# Writes <out dir>/measure.json (flow/power_summary.py); exit status 0 when every check passed.
set -euo pipefail
[[ $# -eq 4 ]] || { sed -n '15p' "$0"; exit 2; }
source "$(dirname "$0")/env.sh"
MODULE="$1"
RUN="$(cd "$2/runs/accepted" && pwd -P)"
TBW="$(cd "$3" && pwd)"; S="$TBW/stim"; R="$TBW/rtlsim"
mkdir -p "$4"; OUT="$(cd "$4" && pwd)"
eval "$("$PY" "$FLOW/unitinfo.py" "$MODULE" --manifest "$MANIFEST")"
for q in verify active idle; do
  [[ -s "$R/$q.json" && -s "$S/$q.hex" ]] || { echo "measure: no RTL run of the $q sequence in $TBW (run flow/tbcheck.sh)"; exit 1; }
done
seqval() { "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sequences"][sys.argv[2]][sys.argv[3]])' "$S/stim.json" "$1" "$2"; }
jval() { "$PY" -c 'import json,sys
v = json.load(open(sys.argv[1]))
for k in sys.argv[2:]: v = v[k]
print(v)' "$@"; }
cd "$OUT"
T0=$(date +%s)

echo "==> $MODULE: plain names, simulation netlist, Icarus SDF"
"$PY" "$TOOLS/legal_names.py" "$RUN/final/nl/$TOP.nl.v" "$RUN/final/sdf/nom_tt_025C_1v80/${TOP}__nom_tt_025C_1v80.sdf" \
  "$RUN/final/spef/nom/$TOP.nom.spef" "$OUT" > legal_names.log
"$PY" "$TOOLS/gen_phys_stubs.py" design.nl.v phys_stubs.v "$MODELS/primitives.v" "$MODELS/$LIB.v" > phys_stubs.log
! grep -q "WARNING" phys_stubs.log || { cat phys_stubs.log; exit 1; }
"$PY" "$TOOLS/strip_phys_cells.py" design.nl.v design.sim.v > strip_phys_cells.log
"$PY" "$TOOLS/sdf_sanitize_for_icarus.py" design.sdf -o design.icarus.sdf > sdf_sanitize.log
"$PY" "$FLOW/ffinit.py" design.sim.v gl_ff_init.vh > ffinit.log
[[ -x "$OUT/vcd_toggles" ]] || { cc -O2 -o "$OUT/vcd_toggles.$$" "$TOOLS/vcd_toggles.c" && mv -f "$OUT/vcd_toggles.$$" "$OUT/vcd_toggles"; }
MAXREC=$("$PY" -c 'import json,sys; print(max(s["records"] for s in json.load(open(sys.argv[1]))["sequences"].values()))' "$S/stim.json")
# compile order of sky130 notes 7.1; -s: only the testbench is elaborated (not every cell of the library as a root)
# shellcheck disable=SC2086
iverilog -g2012 -gspecify -Ttyp -s "$TB_TOP" -o gls.vvp -DUNIT_DELAY='#1' -DCLK_PERIOD_NS="$CLOCK_NS" -DMAXREC="$MAXREC" \
  -DSDF_ANNOTATE="\"$OUT/design.icarus.sdf\"" -DGL_FF_INIT -I "$FLOW/tb" -I "$OUT" $TB_DEFS \
  "$MODELS/primitives.v" "$TOOLS/sky130_timing_icarus_fixes.v" "$MODELS/$LIB.v" phys_stubs.v design.sim.v "$TB_FILE" \
  > iverilog.log 2>&1 || { tail -n 20 iverilog.log; exit 1; }

run_seq() {   # <sequence> [window]: one gate-level run; with "window" the waveform goes through a FIFO to the counter
  local q="$1" win="${2:-}" args tpid end
  args=("+SEQ=$S/$q.hex" "+NREC=$(seqval "$q" records)" "+NCHK=$(seqval "$q" results)")
  if [[ -z "$win" ]]; then
    vvp -n gls.vvp "${args[@]}" +FFINIT=0 > "$q.log" 2>&1 || true
    "$PY" "$FLOW/simlog.py" "$q.log" -o "$q.json" --expect-sdf
    # the same sequence from the complementary initial state of the flip-flops: the results must not depend on it
    vvp -n gls.vvp "${args[@]}" +FFINIT=1 > "${q}_ff1.log" 2>&1 || true
    "$PY" "$FLOW/simlog.py" "${q}_ff1.log" -o "${q}_ff1.json" --expect-sdf
    return
  fi
  end=$(jval "$R/$q.json" window end_ps)          # the window end of the RTL run of this sequence
  rm -f "$q.fifo" "toggles_$q.tsv"; mkfifo "$q.fifo"
  ./vcd_toggles -o "toggles_$q.tsv" --end "$end" "$q.fifo" 2> "toggles_$q.log" &
  tpid=$!
  vvp -n gls.vvp "${args[@]}" "+DUMP=$OUT/$q.fifo" > "$q.log" 2>&1 || true
  # a simulation that ended before it opened the waveform leaves the counter waiting on the FIFO: release it
  grep -q "^WINDOW_START" "$q.log" || { timeout 10 bash -c ": > '$q.fifo'" || kill "$tpid" || true; }
  wait "$tpid" || true
  rm -f "$q.fifo"
  "$PY" "$FLOW/simlog.py" "$q.log" -o "$q.json" --expect-sdf --expect-window --same-window-as "$R/$q.json"
  [[ -s "toggles_$q.tsv" ]] || { echo "measure: no toggle file for $q (see toggles_$q.log)"; return 1; }
}
echo "==> gate-level simulation with SDF: verify, active, idle"
run_seq verify
run_seq active window
run_seq idle window
GLS_S=$(( $(date +%s) - T0 ))

echo "==> activities"
for q in active idle; do
  "$PY" "$TOOLS/toggles_to_activity.py" "toggles_$q.tsv" --scope "$TB_TOP/dut" --period-s "${CLOCK_NS}e-9" \
    -o "activity_$q.tcl" --summary "activity_$q.json"
  "$PY" "$TOOLS/pin_net_consistency.py" design.nl.v "toggles_$q.tsv" "$TB_TOP/dut" > "pin_net_$q.log"
done

echo "==> OpenSTA: power of both windows, timing at tt and ss"
export TOP PERIOD_NS="$CLOCK_NS" NETLIST="$OUT/design.nl.v" SPEF="$OUT/design.spef" CLK_PORT=clk MACRO_INST="" LIB_SRAM=""
export LIB_SC="$LIBDIR/${LIB}__tt_025C_1v80.lib"
export M_OUT="$OUT" M_TOOLS="$TOOLS" M_FLOW="$FLOW" M_LIBDIR="$LIBDIR" M_RUN="$RUN"
in_librelane bash -c '
  for q in active idle; do
    mkdir -p "$M_OUT/sta_$q"
    OUT="$M_OUT/sta_$q" ACT_TCL="$M_OUT/activity_$q.tcl" sta -no_splash -exit "$M_TOOLS/power_sta.tcl" > "$M_OUT/sta_$q/sta.log" 2>&1 ||
      echo "STA_FAILED" >> "$M_OUT/sta_$q/sta.log"
  done
  for c in "tt_025C_1v80 nom" "ss_100C_1v60 max"; do
    set -- $c; mkdir -p "$M_OUT/timing_$1"
    LIB_SC="$M_LIBDIR/sky130_fd_sc_hd__$1.lib" NETLIST="$M_RUN/final/nl/$TOP.nl.v" SPEF="$M_RUN/final/spef/$2/$TOP.$2.spef" \
      SDC="$M_RUN/final/sdc/$TOP.sdc" RPT="$M_OUT/timing_$1" OUT="$M_OUT/timing_$1/timing.json" \
      sta -no_splash -exit "$M_FLOW/sta/unit_timing.tcl" > "$M_OUT/timing_$1/sta.log" 2>&1 ||
      echo "STA_FAILED" >> "$M_OUT/timing_$1/sta.log"
  done'
status=0
for d in sta_active sta_idle timing_tt_025C_1v80 timing_ss_100C_1v60; do
  ! grep -q "STA_FAILED" "$d/sta.log" || { echo "measure: OpenSTA failed in $d:"; tail -n 8 "$d/sta.log"; status=1; }
done
[[ $status -eq 0 ]] || exit 1
for q in active idle; do
  "$PY" "$TOOLS/check_annotation.py" "sta_$q" "$NETLIST" "$LIB_SC" > "sta_$q/annotation.log" || { cat "sta_$q/annotation.log"; status=1; }
done
"$PY" "$TOOLS/check_clock_gates.py" "$RUN/final/nl/$TOP.nl.v" > clock_gates.log || { cat clock_gates.log; status=1; }
"$PY" "$FLOW/power_summary.py" "$MODULE" "$RUN" "$TBW" "$OUT" --manifest "$MANIFEST" --gls-seconds "$GLS_S" \
  --seconds "$(( $(date +%s) - T0 ))" || status=1
exit $status
