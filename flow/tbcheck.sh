#!/usr/bin/env bash
# RTL run of the gate-level testbench of one unit with its three sequences (verify, active, idle): the stimulus and
# the golden model's expectations must pass on the RTL before they are used on the routed netlist. It also gives the
# power windows (cycles and times) that the gate-level runs must reproduce.
# Light (seconds, one thread). Usage: tbcheck.sh <module> <work dir>
# Writes <work dir>/stim/{verify,active,idle}.hex, stim.json and <work dir>/rtlsim/{verify,active,idle}.{log,json}.
set -euo pipefail
[[ $# -eq 2 ]] || { sed -n '5p' "$0"; exit 2; }
source "$(dirname "$0")/env.sh"
MODULE="$1"; mkdir -p "$2"; WORK="$(cd "$2" && pwd)"
eval "$("$PY" "$FLOW/unitinfo.py" "$MODULE" --manifest "$MANIFEST")"
"$PY" "$FLOW/stim.py" "$MODULE" "$WORK/stim" --manifest "$MANIFEST" --ops "${OPS:-2000}" --idle "${IDLE_CYCLES:-1000}"
S="$WORK/stim"; R="$WORK/rtlsim"; mkdir -p "$R"
seqval() { "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sequences"][sys.argv[2]][sys.argv[3]])' "$S/stim.json" "$1" "$2"; }
MAXREC=$("$PY" -c 'import json,sys; print(max(s["records"] for s in json.load(open(sys.argv[1]))["sequences"].values()))' "$S/stim.json")
# shellcheck disable=SC2086
iverilog -g2012 -Wall -Wno-timescale -s "$TB_TOP" -o "$R/rtl.vvp" -I "$FLOW/tb" -DCLK_PERIOD_NS="$CLOCK_NS" \
  -DMAXREC="$MAXREC" $TB_DEFS "$TB_FILE" "$RTL_FILE" > "$R/iverilog.log" 2>&1 || { cat "$R/iverilog.log"; exit 1; }
[[ ! -s "$R/iverilog.log" ]] || { echo "tbcheck: compiler messages:"; cat "$R/iverilog.log"; exit 1; }
status=0
for q in verify active idle; do
  vvp -n "$R/rtl.vvp" "+SEQ=$S/$q.hex" "+NREC=$(seqval "$q" records)" "+NCHK=$(seqval "$q" results)" > "$R/$q.log" 2>&1 || true
  win=(); [[ "$q" == verify ]] || win=(--expect-window)
  "$PY" "$FLOW/simlog.py" "$R/$q.log" -o "$R/$q.json" "${win[@]}" || status=1
done
# the windows must hold what the stimulus was made for
"$PY" - "$S/stim.json" "$R" <<'PY' || status=1
import json, sys
stim, r = json.load(open(sys.argv[1])), sys.argv[2]
bad = []
for q in ("active", "idle"):
    w = json.load(open(f"{r}/{q}.json")).get("window") or {}
    s = stim["sequences"][q]
    if w.get("ops") != s["window_ops"]:
        bad.append(f"{q}: {w.get('ops')} operations in the window, the stimulus has {s['window_ops']}")
    if s.get("window_cycles") is not None and w.get("cycles") != s["window_cycles"]:
        bad.append(f"{q}: window of {w.get('cycles')} cycles, expected {s['window_cycles']}")
    if "window_sets" in s and w.get("sets") != s["window_sets"]:
        bad.append(f"{q}: {w.get('sets')} sets in the window, the stimulus has {s['window_sets']}")
print("tbcheck windows: " + ("as the stimulus says" if not bad else "; ".join(bad)))
sys.exit(1 if bad else 0)
PY
[[ $status -eq 0 ]] || { echo "tbcheck: $MODULE: the testbench does not pass on the RTL (see $R)"; exit 1; }
echo "tbcheck: $MODULE: verify, active and idle pass on the RTL"
