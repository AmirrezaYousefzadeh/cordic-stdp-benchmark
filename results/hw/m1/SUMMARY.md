# Post-layout results of the arithmetic units (sky130, LibreLane)

Unit set `m1`: manifest `rtl/gen_mult/manifest.json` (sha256 `2bbb928fbb33`). Written by `flow/collect.py` from `results/hw/m1/<module>/summary.json` (2 modules). Full numbers: `summary.csv`; every checklist row of a unit: its `summary.json`. How the numbers are made: `flow/README.md`.

- Tools: LibreLane v3.0.16, OpenROAD `dcf3613`, OpenSTA 2.7.0, open_pdks 8afc834, Icarus 14.0 (devel) (s20260301-664-g9cfecc9c9-dirty); flow_notes tools of commit `012a620`.
- Hardening: clock 100 ns for every unit, LibreLane's default SDC (port delays 20 % of the period, clock uncertainty 0.25 ns for setup and hold, derating 5 %, output load 33.442 fF), utilisation ladder 50/40/30/20 %, hold margin 0.1 ns after CTS raised only if hold fails, design repair after global routing, no port buffers, no diodes, decap-free fill, drive-1 cells in synthesis (remedy A), no delay cells as buffers (remedy B), `clkbuf_16` at the clock root.
- Sign-off: setup and hold at all 9 corners (tt, ss, ff x nominal, minimum, maximum parasitics); the table gives the worst of the 9.
- Area: standard cells of the routed netlist without fill, tap, decap (endcap) and diode cells. "flow" = cells the flow inserted: clock buffers / hold buffers / other buffers.
- min period: tt 1.8 V 25 C, nominal parasitics, the unit's own slowest path (ports without external delay).
- Energy: tt 1.8 V 25 C, 10 MHz. E/op = (internal + switching power of the active window) x T / M, with M operations back to back in T cycles. "above idle" = the same minus the idle dynamic power over those cycles (the idle power is the clock network and the flip-flops' clock pins: what clock gating would remove). Leakage is given apart. The ports carry no external load in the power analysis.
- Trace units (shiftdecay): the operation is one decay update; the set cycles inside the window are charged to the decays.

| module | method, form | role (c) | Fo | util % (hold margin ns) | cells | cell area µm² | FF | flow (clk/hold/other) | worst setup / hold ns | min period ns (fmax MHz) | latency | cycles/op | E/op pJ | above idle pJ | idle dyn µW | leak nW | checklist |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `comb_sq_f8` | M3 combinational | SQ (-) | 8 | 50 (0.1) | 1407 | 10165 | 42 | 95 (15/0/80) | 77.67 / 0.138 | 7.87 (127) | 2 | 1.000 | 28.981 | 24.466 | 45.14 | 4.41 | pass (1 open) |
| `cordic_sq_iter_f8_n6` | M1 iterative | SQ (-) | 8 | 50 (0.1) | 632 | 5364 | 76 | 173 (21/75/77) | 75.48 / 0.105 | 5.74 (174) | 14 | 14.000 | 178.314 | 95.344 | 59.26 | 2.54 | pass (1 open) |
