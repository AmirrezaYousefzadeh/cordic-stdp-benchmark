# flow/: post-layout area, timing and energy of small arithmetic units (sky130, LibreLane 3.0.16)

One script-driven pipeline for the RTL units of a manifest (`rtl/gen*/manifest.json`): harden, verify the routed
netlist bit-exact against the golden model, measure energy per operation, check every row of the flow notes'
checklist, write `results/hw/<tag>/<module>/summary.json`. Written by the hardware-flow agent, 2026-12-04/05, after
reading flow_notes `ANNOUNCEMENTS.md` (to 2026-12-01) and the sky130 notes 6.24. `tools/` holds unmodified copies of
the flow_notes tools of commit `012a620` (`tools/COMMIT`, with the sha256 of each file; `env.sh` checks them).

## Run a whole manifest (one command, through the job queue)

    MIN_PER_UNIT=15 flow/submit_manifest.sh rtl/gen2/manifest.json --tag v1 --lanes 6        # 49 exponential units
    MIN_PER_UNIT=45 flow/submit_manifest.sh rtl/gen_mult/manifest.json --tag m1 --lanes 4    # 8 squaring units
    # each submission prints its lane job names (cordic_hw_<tag>_<time>_l<k>) and the command that waits for them;
    # unit logs: flow/runs/<tag>/<module>.log; a lane's own log: jobq log <lane job name>
    flow/collect.py --tag v1 --manifest rtl/gen2/manifest.json      # results/hw/v1/SUMMARY.md and summary.csv
    flow/collect.py --tag m1 --manifest rtl/gen_mult/manifest.json

- `--tag` names the unit set. Work goes to `flow/runs/<tag>/<module>/`, results to `results/hw/<tag>/`. A tag belongs
  to one manifest file (`flow/runs/<tag>/MANIFEST`); another manifest under the same tag is refused. The sets reuse
  module names with other constants (`lut_r1_fo8` is c = 1/40 in `rtl/gen`, 1/32 in `rtl/gen2`), so the summary
  carries `c`, the manifest path and sha256, the RTL's sha256 and the tag, and `collect.py` refuses a results
  directory with more than one tag or manifest version.
- Each lane is one queue job (2 threads, 4 GB, 10 min per unit declared; no `--high`) that runs its units one after
  the other. Entries marked `probe_only` are skipped. Resources measured: see "Resources" below.
- Never submit a tag while lanes of an earlier submission of that tag are still in the queue (the script refuses).
- The command can be repeated: a hardening is reused only when its stamp is identical (configuration, RTL file,
  SDC, cell list, ladder and sign-off scripts, manifest entry, manifest sha256, utilisations, threads, hash seed);
  otherwise the earlier runs are moved to `harden/old_<time>/` and the unit is hardened again. `FORCE=1` hardens again.
- One unit: `jobq add --name cordic_hw_<tag>_<module> --threads 2 --mem 4 --time 20m -- flow/run_unit.sh <module> <manifest> --tag <tag>`.
- A lane's exit status is 1 when any of its units failed a step or a checklist row; the lane goes on with the next unit.

## Steps (`run_unit.sh`)

| step | script | what it does |
|---|---|---|
| versions | `env.sh` `check_versions` | LibreLane 3.0.16, OpenROAD `dcf3613`, OpenSTA 2.7.0, Yosys 0.62, Icarus `s20260301-664`, open_pdks `8afc834`, and the copied tools against `tools/COMMIT`; stops on a mismatch |
| stimulus, RTL run | `tbcheck.sh`, `stim.py`, `golden.py` | three record sequences from the golden model (verify, active, idle); the model must reproduce every vector of the unit's vector file (and every step count of a variable-latency unit); the gate-level testbench and the sequences must pass on the RTL first; gives the power windows |
| hardening | `harden_unit.sh`, `tools/harden_ladder.sh`, `signoff_unit.sh` | LibreLane to `STAPostPNR` under the hardening policy (ladder 50/40/30/20 %, watchdog, hold retries), accepted on LibreLane's slacks and an own 9-corner sign-off (`tools/hold_sta.tcl`) |
| verification | `measure_unit.sh`, `tb/tb_gl_{pipe,iter,trace}.v` | Icarus, SDF of the tt corner annotated, exhaustive vectors through the real handshake, from two complementary initial states of the flip-flops; any SDF message or mismatch stops the unit |
| power | `measure_unit.sh`, `tools/vcd_toggles.c`, `tools/toggles_to_activity.py`, `tools/power_sta.tcl`, `tools/check_annotation.py` | active and idle windows simulated with SDF (every output checked), toggles counted from the waveform stream, OpenSTA per-pin power at tt 1.8 V 25 °C with the nominal SPEF |
| timing facts | `sta/unit_timing.tcl` | unclocked registers, minimum clock period at tt (nominal SPEF) and ss (maximum SPEF) |
| summary | `power_summary.py`, `summarize.py` | `measure.json`, then `summary.json` with the 31 checklist rows; small reports copied next to it |
| table | `collect.py` | `SUMMARY.md` and `summary.csv`, one row per module |

Other scripts: `MANIFEST=<abs manifest> flow/selftest.sh <work dir>` (mutants of every sequence must fail: 27 of 27
caught on the RTL with the first manifest on 4 Dec, and a gate-level mutant failed too; not repeated on gen2), `repro.sh <module> <manifest> --tag <tag>` (second hardening in `flow/rep1/<tag>`, same path
length, compares every number and the layout files; **not run**: the coordinator dropped it for phase 1, so the
checklist row "hardened and measured twice" is open in every summary, and the script is untested in its tagged form),
`ffinit.py`, `harden_summary.py`, `simlog.py`, `unitinfo.py`, `run_lane.sh`.

## Energy definition

- Operating point: tt, 1.8 V, 25 °C, clock 100 ns (10 MHz), nominal parasitics.
- **Active window:** 16 warm-up operations, then M = 2000 operations back to back between the window marks, then 8
  more; activities are counted only between the marks (T cycles). `P_active` = internal + switching + leakage,
  `E_dyn_per_op = (internal + switching) × T × 100 ns / M`, `cycles_per_op = T / M` (measured; for the variable-latency
  unit it is the mean latency of the operand stream).
- **Idle window:** clock running, no valid or start, inputs held, 1000 cycles: `P_idle_dyn` (clock buffers and the
  flip-flops' clock pins: what clock gating would remove) and leakage. `E_dyn_per_op_above_idle` subtracts it.
- Operands, i.i.d., seed 20261204, the same stream for all units of a role: r1 from `operands/r1_dt_hist.json`
  restricted to dt < 256; r2 from `operands/r2_wcode_hist.json`; mul: n = {X, e}, e = `ref_exp(dt)` of an r1 dt with the
  manifest's r1 constant, X uniform in [1, 3) × 2^Fo; any other role (r3): uniform over the bus. One function per role
  in `stim.py` (`OPERANDS`).
- Trace units: set, then decays until a decay no longer changes the stored value, repeated, M decays in total; the set
  cycles inside the window are charged to the decays (`sets_in_window`, `cycles_per_op` slightly above 1). Energy per
  set alone is not reported (average power cannot separate it).
- Also reported: power by cell class (flip-flops, clock buffers, hold buffers, other buffers of the flow, logic),
  the endcap decaps' leakage apart, and the energy the outputs would spend on the SDC's 33.4 fF load
  (`E_output_load_per_op_pJ`): the power analysis itself (`tools/power_sta.tcl`, unchanged) leaves the ports unloaded
  and the inputs with ideal slews.

## Decisions (owner not reachable; all stated in every summary)

1. Clock 100 ns for every unit, one clock, LibreLane's default SDC copied to `sdc/unit.sdc`: no exception, port delays
   20 % of the period (setup and hold), clock uncertainty 0.25 ns for setup **and hold**, derating 5 %, output load
   33.442 fF, inputs driven by `inv_2`.
2. Hold margin: LibreLane's 0.1 ns after CTS; the ladder raises it by 0.1 ns at the same utilisation when hold fails
   at any of the 9 corners. The accepted margin is in the summary (`hardening.hold_margin_ns`).
3. Utilisation ladder 50/40/30/20 %, density = utilisation + 10; no per-unit tuning.
4. Notes 5.1 settings: no port buffers, no port diodes, no antenna repair, decap-free fill, remedy A
   (`SYNTH_EXCLUDED_CELL_FILE`), remedy B (`EXTRA_EXCLUDED_CELLS`); `CTS_ROOT_BUFFER` stays `clkbuf_16`.
5. **`RUN_POST_GRT_DESIGN_REPAIR: true` with `GRT_DESIGN_REPAIR_MAX_SLEW_PCT: 30` for every unit** (added 5 Dec).
   - Without the repair `bitprod_iter_r1_fo8_g0` kept 22 slew violations at nominal tt (0.85 ns against 0.75 ns on
     output nets that carry the SDC's load behind an unsized `buf_1`, notes 1.1); with it 0.
   - With LibreLane's default 10 % margin a larger unit (`cordic_iter_r3_fo12_m13g5`) still kept 11 pins of one net
     at 0.86 ns; with 30 % none. The repair works on global routes, and the final routes can be slower.
   - **The price of 30 %** (the six phase-1 units, 10 % → 30 %): it also buffers nets between 0.53 and 0.68 ns.
     Cells +0 to +17, E/op +3.6 % (`lut_r1_fo8`), +4.8 % (`lut_r2_fo8`), +0.8 % (`cordic_unrolled`), +0.5 %
     (`cordic_iter`), −0.1 % (`bitprod_iter`), 0 (`shiftdecay`). The later repair also makes short paths faster: the
     worst hold slack of three units fell from +0.13 to +0.01 … +0.02 ns (still met at all 9 corners).
   - `SLEW_MARGIN_PCT=10 flow/submit_manifest.sh ...` hardens a whole set with the default margin instead (the six
     phase-1 units then pass every row; the slew row fails on units like the one above, by a few pins). One value
     per set: `collect.py` refuses a table with mixed settings.
6. Testbench timing follows the SDC: inputs change at 20 % of the period, outputs are checked at 80 %, window marks
   at 10 %. The iterative testbench starts the next operation in the done cycle (it reads busy/done at 10 %).
7. **Flip-flops start from defined values in the gate-level runs** (`ffinit.py`): registers without reset start at X,
   and the simulator could not resolve a counter bit whose load value does not depend on its old value
   (`cordic_iter`); silicon has no X. All flip-flop outputs are forced at time 0 and released after the first clock
   edge; the verification runs from a pseudo-random pattern and from its complement, and both must pass.
8. Flip-flop row of the checklist: more flip-flops than the RTL declares, or any latch, fails. Fewer are accepted and
   noted in the summary (`notes`) and in the table: synthesis merges register bits that are equal for every input
   (`lut_r2_fo8`, c = 0.25/256: y[6] = y[7] for n = 0 … 256, so 9 of 10), and the exhaustive gate-level verification
   covers every output bit.
9. Minimum period: tt, nominal SPEF, the period at which the worst setup slack is zero with no external delay at the
   ports (the unit's own slowest path, with the sign-off's uncertainty and derating). The layout was made for 100 ns.

## What a new unit set needs

- Manifest entries with `name`, `unit`, `protocol` (pipe, iter, trace), `role`, `fo`, `c`, `NB`, `latency`, `flops`,
  `file`, `vec`, `n_vec`, and either `model_module`/`model_fn`/`model_kwargs` or a unit kind listed in `golden.py`
  `GOLDEN`. Optional: `YB` (output bits, default Fo + 1), `variable_latency` with `latency_overhead`, `latency_max`,
  `vec_steps` (and `n_underflow` if inputs that underflow make no step), `probe_only`.
- A new role: one function in `stim.py` `OPERANDS` (default: uniform). A new protocol: a testbench in `tb/`, an entry
  in `unitinfo.py` `TESTBENCH` and a sequence generator in `stim.py` `PROTOCOLS`.

## Resources (measured)

Measured on 5 Dec in lanes of 2 threads (queue records and `summary.json`: `run`, `hardening.seconds`):

| unit | cells | hardening | verification + power | total | note |
|---|---|---|---|---|---|
| small units, up to about 800 cells and 512 vectors (LUT, shiftdecay, unrolled, iterative Fo 8) | 36 to 764 | 50 to 180 s | 3 to 16 s | 1 to 3.5 min | one attempt at 50 % |
| `lut_r2_fo2` | 19 | 243 s | 3 s | 4 min | 50, 40 and 30 % stop at the power grid (below), accepted at 20 % |
| `cordic_iter_r3_fo12_m13g5` (32 768 vectors, 14 cycles each) | 899 | 513 to 603 s | 10 to 11.5 min | 18 to 22 min | the two exhaustive gate-level runs take the time |
| `tracemul_mul_fo4` (8 704 vectors, pipe) | 281 | 63 s | 5 s | 70 s | `tracemul_mul_fo8` was not run |
| `comb_sq_f8` (65 536 vectors, pipe) | 1407 | 124 s | 95 s | 3.8 min | |
| `cordic_sq_iter_f8_n6` (65 536 vectors, 14 cycles each) | 632 | 123 s | 11.5 min | 13.7 min | the F16 squaring units have 78 561 vectors and up to 25 cycles: expect 25 to 45 min (not measured) |
| `pow2_r1_fo12_f11g0` (a 2^11-entry table in logic) | 1703 after synthesis | not finished in 53 min | | | detailed routing at 50 %: 3233 violations falling to 2 over 33 iterations, then no progress; the job was cancelled by hand. In a batch the router goes on, and if errors remain the ladder takes 40 % |

- Peak memory of a lane: 0.6 to 1.2 GB (LibreLane steps at most 1.0 GB; 1.6 GB seen during the long routing of the
  pow2 unit); 4 GB are declared.
- Hardening time includes the ladder's watchdog interval, set to 15 s here (60 s cost up to a minute per unit).
- Expected for the 49 units of `rtl/gen2` in 6 lanes: about 1 to 1.5 h; most units take 1 to 4 min, the Fo 12 units of
  role r3 (32 768 vectors) and the table-heavy Fo 12 units (pow2, LUT) 20 to 45 min each. The 8 squaring units in 4
  lanes: about 1 h.

## What to watch in a batch

- **A lane with exit status 1** names the failed unit and its reason in `jobq log`; the others are not affected.
  `flow/collect.py` lists units without a summary as missing. A failed unit leaves no old summary behind.
- **The smallest units step down the ladder for the power grid, not for routing.** LibreLane's default strap offset
  (16.32 µm) needs a core at least 21.2 µm wide: `lut_r2_fo2` (19 cells) fails `OpenROAD.GeneratePDN` (`PDN-0185`)
  at 50, 40 and 30 % and is accepted at 20 %. `lut_r2_fo4` (36 cells) fits at 50 %. A trial with offsets of 5 µm
  (`flow/extra/pdn_offset5.yaml`) was accepted at 40 % (50 % failed in legalisation after CTS) and changed E/op by
  0.7 % (0.863 → 0.857 pJ), so the default grid is kept; the utilisation of each unit is in the table.
- **Slew row** (decision 5): if a unit fails it, read `max slew` in
  `flow/runs/<tag>/<module>/harden/runs/accepted/*stapostpnr*/nom_tt_025C_1v80/checks.rpt`. Any flow setting must be
  changed for the whole set (`CONFIG_EXTRA_FILE=<yaml lines>` before `submit_manifest.sh` adds settings to every
  configuration; `collect.py` refuses a table whose units were hardened with different settings).
- **Flip-flop notes**: "n of m declared" means synthesis merged equal register bits (decision 8); more flip-flops
  than declared, or a latch, fails the row.
- **Hold column**: a unit without a register-to-register path (shiftdecay) shows about +19.4 ns: its worst hold
  path starts at an input port and the figure is the SDC's 20 ns port delay, not a property of the layout. The other
  units show +0.01 to +0.13 ns at the fast corner (0 to 75 hold buffers): with the 30 % slew margin the repair after
  global routing makes short paths faster after the hold repair, and four units ended at +0.013 to +0.024 ns.
- **Hold retries**: none so far, but expect some in a batch for the reason above: the ladder then hardens the unit
  again at the same utilisation with a 0.2 ns margin (one more hardening time, more hold buffers; the margin of each
  unit is in the table).
- **Routing of table-heavy units** (pow2 and LUT at Fo 12): slow convergence at 50 %; the ladder steps to 40 % if DRC
  errors remain, and the watchdog stops a run above 3 000 violations after 10 iterations.
- If `rtl/gen2` or a model file changes after a unit ran, the stamp changes and the unit is hardened again; a summary
  made from another manifest version makes `collect.py` stop until that unit is run again.
- The reproducibility row stays open (`flow/repro.sh` not run).

## Known limits

- Activities come from Icarus with typical-corner SDF cell delays (no wire delays, no timing checks): a measurement
  tool, as the notes say; glitch power depends on the simulator's pulse filtering.
- One operand stream per role; a trace unit is driven with one trace at a time, while an engine that serves many
  traces presents unrelated values in consecutive cycles (more toggling than measured here).
- Stand-alone hardening gives every unit its own clock tree (three `clkbuf_16` for 10 to 31 flip-flops) and fan-out
  buffers on its input ports; both are in the energy, and the class breakdown shows their share.
