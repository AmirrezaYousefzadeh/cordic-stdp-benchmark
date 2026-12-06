# Post-layout results of the arithmetic units (sky130, LibreLane)

Unit set `phase1_c40`: manifest `rtl/gen/manifest.json` (sha256 `d917703c6fef`). Written by `flow/collect.py` from `results/hw/phase1_c40/<module>/summary.json` (6 modules). Full numbers: `summary.csv`; every checklist row of a unit: its `summary.json`. How the numbers are made: `flow/README.md`.

- Tools: LibreLane v3.0.16, OpenROAD `dcf3613`, OpenSTA 2.7.0, open_pdks 8afc834, Icarus 14.0 (devel) (s20260301-664-g9cfecc9c9-dirty); flow_notes tools of commit `012a620`.
- Hardening: clock 100 ns for every unit, LibreLane's default SDC (port delays 20 % of the period, clock uncertainty 0.25 ns for setup and hold, derating 5 %, output load 33.442 fF), utilisation ladder 50/40/30/20 %, hold margin 0.1 ns after CTS raised only if hold fails, design repair after global routing, no port buffers, no diodes, decap-free fill, drive-1 cells in synthesis (remedy A), no delay cells as buffers (remedy B), `clkbuf_16` at the clock root.
- Sign-off: setup and hold at all 9 corners (tt, ss, ff x nominal, minimum, maximum parasitics); the table gives the worst of the 9.
- Area: standard cells of the routed netlist without fill, tap, decap (endcap) and diode cells. "flow" = cells the flow inserted: clock buffers / hold buffers / other buffers.
- min period: tt 1.8 V 25 C, nominal parasitics, the unit's own slowest path (ports without external delay).
- Energy: tt 1.8 V 25 C, 10 MHz. E/op = (internal + switching power of the active window) x T / M, with M operations back to back in T cycles. "above idle" = the same minus the idle dynamic power over those cycles (the idle power is the clock network and the flip-flops' clock pins: what clock gating would remove). Leakage is given apart. The ports carry no external load in the power analysis.
- Trace units (shiftdecay): the operation is one decay update; the set cycles inside the window are charged to the decays.

| module | method, form | role (c) | Fo | util % (hold margin ns) | cells | cell area µm² | FF | flow (clk/hold/other) | worst setup / hold ns | min period ns (fmax MHz) | latency | cycles/op | E/op pJ | above idle pJ | idle dyn µW | leak nW | checklist |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `bitprod_iter_r1_fo8_g0` | B3 iterative | R1 (0.025) | 8 | 50 (0.1) | 438 | 3252 | 24 | 45 (5/20/20) | 76.80 / 0.133 | 6.23 (161) | 10 | 10.000 | 68.530 | 46.053 | 22.48 | 1.32 | pass (1 open) |
| `cordic_iter_r1_fo8_m9g1` | C1 iterative | R1 (0.025) | 8 | 50 (0.1) | 729 | 5189 | 31 | 87 (6/16/65) | 63.04 / 0.115 | 8.50 (118) | 10 | 10.000 | 83.113 | 56.702 | 26.41 | 2.44 | pass (1 open) |
| `cordic_unrolled_r1_fo8_m9g1` | C1 unrolled | R1 (0.025) | 8 | 50 (0.1) | 744 | 5081 | 20 | 77 (5/3/69) | 55.94 / 0.017 | 21.93 (46) | 2 | 1.000 | 32.819 | 30.805 | 20.14 | 2.29 | pass (1 open) |
| `lut_r1_fo8` | B1 single-cycle | R1 (0.025) | 8 | 50 (0.1) | 213 | 1430 | 10 | 35 (3/0/32) | 74.28 / 0.024 | 2.87 (349) | 1 | 1.000 | 3.440 | 2.379 | 10.61 | 0.62 | pass (1 open) |
| `lut_r2_fo8` | B1 single-cycle | R2 (0.00097656) | 8 | 50 (0.1) | 164 | 1115 | 9 | 27 (4/0/23) | 75.89 / 0.013 | 2.16 (463) | 1 | 1.000 | 2.029 | 0.967 | 10.62 | 0.56 | pass (1 open); note: flip-flops: 9 of the 10 declared (synthesis merged equivalent or constant register bits) |
| `shiftdecay_r1_fo8_k5g4` | B2 trace update | R1 (0.031749) | 8 | 50 (0.1) | 132 | 1231 | 22 | 13 (7/0/6) | 73.73 / 19.414 | 3.08 (324) | 1 | 1.006 | 2.987 | 0.777 | 21.97 | 0.56 | pass (1 open) |
