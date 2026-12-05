# RTL agent, final unit set: status

Final state, 2026-12-05. `tb/run_all2.sh` (no arguments) regenerates `rtl/gen2` and `tb/vec2`, simulates and lints
all 50 modules and writes `results/rtl2/VERIFY.md`: **PASS, 50 modules, 0 failures** (golden model
`model/exp_units.py` sha256 `ac614a3e18e6...`, spec draft 4: no step on underflow).

## Done
- Generator `rtl/gen_units.py --set final` (output `rtl/gen2`, `tb/vec2`; `--gen-dir`, `--vec-dir`,
  `--csd-form`). Without options it still writes batch 1, byte-identical except the model sha line (checked in a
  scratch directory with `diff -r`). Settings from `model/sizing.py`.
- 50 modules: r1 27 (Fo 4, 8, 12), r2 9 (Fo 2 LUT; 4, 8), r3 12 (F 8, 12; `lut_r3_fo12` is `probe_only`), mul 2.
- New: `recode_iter` (C2), `bitprod_unrolled ..._csd<t>` and `..._tail<b>`, `shiftdecay ..._ceil` (k 5, g 5),
  `tracemul_mul_fo<Fo>` (golden model `model/trace_mul.py`, new file), testbench `tb/tb_iterv.v`,
  `tb/run_sims.py --manifest/--out/--only`, `tb/run_all2.sh`.
- The batch-1 path of the edited `tb/run_sims.py` was run with `--out` in a scratch directory: 95 modules pass and
  its `VERIFY.md` equals `results/rtl/VERIFY.md` except the date line. `rtl/gen`, `tb/vec`, `results/rtl` untouched.

## Not done
- No Yosys probe of this set (coordinator's decision). `rtl/synth_probe.py` is unchanged and reads `rtl/gen` only.
  So the synthesised flip-flop and latch counts were not compared with the RTL for this set (lint only), and the
  area choices below are not measured.
- The step-limit counter of `recode_iter` exists in the generator but no module of the set needs it (the limit
  W + 2 is never reached); that branch was never simulated.
- The tail of `bitprod_unrolled` is implemented for c = a power of two only (asserted; true for r3).
- `specs/rtl_units.md` does not describe the final set.

## Decisions taken
- `recode_iter`: latency = steps + 1 (the load cycle), checked for every vector. Residual in sign-magnitude form;
  index by bit tests on |z|; ROM holds only the entries that occur; multiplier W x (W+1) with the first step
  bypassed (Y = 2^W, so the product is E itself); stop test on the residual being written, and on r (or
  underflow) at load; no step counter.
- Shift-and-add constants are written as the signed shifted additions of `spt_approx` (terms recovered as
  `spt_approx(K, j) - spt_approx(K, j-1)`), not as `Y * K'` (`--csd-form mul` writes that form for a comparison).
- `tracemul`: exact for every X and e = 0 .. 2^Fo; no limiter (it cannot act there). Output bus Fo + 5 bits:
  manifest field `YB`; `tb_pipe.v` is unchanged and compiled with `-DFO=YB-1`.
- Same module names as batch 1 where kind and parameters coincide (e.g. `lut_r1_fo4`), but r1 now has c = 1/32:
  run directories keyed by module name must not be shared between the two manifests.
