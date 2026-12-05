#!/usr/bin/env bash
# Mutation self-test of the gate-level testbenches (as tb/run_sims.py does for the RTL testbenches): a testbench must
# fail when one expected value of a sequence is wrong, when a record is missing, and when the stated latency is wrong.
# It runs on the RTL (the same testbench and record files as the gate-level runs), for one module per protocol.
# Light (seconds). Usage: MANIFEST=<abs manifest.json> selftest.sh <work dir> [module ...]   (default: one module per protocol)
# Needs the outputs of tbcheck.sh in <work dir>/<module> (it runs tbcheck.sh when they are missing).
set -euo pipefail
[[ $# -ge 1 ]] || { sed -n '5p' "$0"; exit 2; }
source "$(dirname "$0")/env.sh"
[[ -n "$MANIFEST" ]] || { echo "selftest: set MANIFEST=<absolute path of the manifest.json> in the environment"; exit 2; }
export MANIFEST
mkdir -p "$1"; BASE="$(cd "$1" && pwd)"; shift
MODULES=("$@")
[[ ${#MODULES[@]} -gt 0 ]] || mapfile -t MODULES < <("$PY" - "$MANIFEST" <<'PY'
import json, sys
seen = {}
for e in json.load(open(sys.argv[1]))["modules"]:
    seen.setdefault(e["protocol"], e["name"])
print("\n".join(seen.values()))
PY
)
fail=0
for M in "${MODULES[@]}"; do
  W="$BASE/$M"
  [[ -s "$W/rtlsim/rtl.vvp" && -s "$W/stim/stim.json" ]] || "$FLOW/tbcheck.sh" "$M" "$W" > /dev/null
  S="$W/stim"; T="$W/selftest"; mkdir -p "$T"
  seqval() { "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["sequences"][sys.argv[2]][sys.argv[3]])' "$S/stim.json" "$1" "$2"; }
  for q in verify active idle; do
    NREC=$(seqval "$q" records); NCHK=$(seqval "$q" results)
    # mutant 1: the least significant bit (an expected output bit) of one record in the middle of the sequence,
    # or, for the idle sequence, of one of the warm-up operations, flipped
    "$PY" - "$S/$q.hex" "$T/$q.bit.hex" "$q" <<'PY'
import sys
src, dst, q = sys.argv[1:]
lines = open(src).read().split()
k = 5 if q == "idle" else len(lines) // 3
lines[k] = "%0*x" % (len(lines[k]), int(lines[k], 16) ^ 1)
open(dst, "w").write("\n".join(lines) + "\n")
PY
    for mut in "bit:$T/$q.bit.hex:$NREC:$NCHK" "short:$S/$q.hex:$((NREC + 1)):$NCHK" "count:$S/$q.hex:$NREC:$((NCHK + 1))"; do
      IFS=: read -r name file nrec nchk <<< "$mut"
      rc=0; vvp -n "$W/rtlsim/rtl.vvp" "+SEQ=$file" "+NREC=$nrec" "+NCHK=$nchk" > "$T/$q.$name.log" 2>&1 || rc=$?
      if "$PY" "$FLOW/simlog.py" "$T/$q.$name.log" > /dev/null; then
        echo "selftest $M $q $name: MISSED (the mutant passed)"; fail=1
      else
        echo "selftest $M $q $name: caught ($(grep -m1 -E '^(FAIL|ERROR)' "$T/$q.$name.log" | cut -c1-110))"
      fi
    done
  done
done
[[ $fail -eq 0 ]] && echo "selftest: every mutant was caught" || { echo "selftest: FAILED"; exit 1; }
