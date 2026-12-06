# Post-layout results of the arithmetic units (sky130, LibreLane)

Unit set `v1`: manifest `rtl/gen2/manifest.json` (sha256 `2e8f96207ead`). Written by `flow/collect.py` from `results/hw/v1/<module>/summary.json` (48 modules, 1 without a result). Full numbers: `summary.csv`; every checklist row of a unit: its `summary.json`. How the numbers are made: `flow/README.md`.

- Tools: LibreLane v3.0.16, OpenROAD `dcf3613`, OpenSTA 2.7.0, open_pdks 8afc834, Icarus 14.0 (devel) (s20260301-664-g9cfecc9c9-dirty); flow_notes tools of commit `012a620`.
- Hardening: clock 100 ns for every unit, LibreLane's default SDC (port delays 20 % of the period, clock uncertainty 0.25 ns for setup and hold, derating 5 %, output load 33.442 fF), utilisation ladder 50/40/30/20 %, hold margin 0.1 ns after CTS raised only if hold fails, design repair after global routing, no port buffers, no diodes, decap-free fill, drive-1 cells in synthesis (remedy A), no delay cells as buffers (remedy B), `clkbuf_16` at the clock root.
- Sign-off: setup and hold at all 9 corners (tt, ss, ff x nominal, minimum, maximum parasitics); the table gives the worst of the 9.
- Area: standard cells of the routed netlist without fill, tap, decap (endcap) and diode cells. "flow" = cells the flow inserted: clock buffers / hold buffers / other buffers.
- min period: tt 1.8 V 25 C, nominal parasitics, the unit's own slowest path (ports without external delay).
- Energy: tt 1.8 V 25 C, 10 MHz. E/op = (internal + switching power of the active window) x T / M, with M operations back to back in T cycles. "above idle" = the same minus the idle dynamic power over those cycles (the idle power is the clock network and the flip-flops' clock pins: what clock gating would remove). Leakage is given apart. The ports carry no external load in the power analysis.
- Trace units (shiftdecay): the operation is one decay update; the set cycles inside the window are charged to the decays.

| module | method, form | role (c) | Fo | util % (hold margin ns) | cells | cell area µm² | FF | flow (clk/hold/other) | worst setup / hold ns | min period ns (fmax MHz) | latency | cycles/op | E/op pJ | above idle pJ | idle dyn µW | leak nW | checklist |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `lut_r1_fo4` | B1 single-cycle | R1 (0.03125) | 4 | 50 (0.1) | 61 | 514 | 6 | 9 (3/0/6) | 77.19 / 0.024 | 1.45 (691) | 1 | 1.000 | 1.372 | 0.513 | 8.59 | 0.28 | pass (1 open) |
| `cordic_iter_r1_fo4_m5g2` | C1 iterative | R1 (0.03125) | 4 | 50 (0.1) | 285 | 2226 | 23 | 48 (6/16/26) | 73.91 / 0.116 | 4.03 (248) | 6 | 6.000 | 33.842 | 20.470 | 22.29 | 1.02 | pass (1 open) |
| `cordic_unrolled_r1_fo4_m5g2` | C1 unrolled | R1 (0.03125) | 4 | 50 (0.1) | 181 | 1421 | 15 | 24 (4/4/16) | 78.12 / 0.021 | 6.39 (156) | 2 | 1.000 | 4.345 | 2.965 | 13.80 | 0.70 | pass (1 open) |
| `recode_iter_r1_fo4_g1s4` | C2 iterative | R1 (0.03125) | 4 | 50 (0.1) | 285 | 2131 | 18 | 35 (3/12/20) | 74.32 / 0.114 | 4.21 (238) | 4 | 2.293 | 11.170 | 7.786 | 14.75 | 1.15 | pass (1 open) |
| `bitprod_iter_r1_fo4_g0` | C3 iterative | R1 (0.03125) | 4 | 50 (0.1) | 181 | 1428 | 18 | 37 (3/15/19) | 77.26 / 0.118 | 3.91 (256) | 9 | 9.000 | 24.522 | 11.262 | 14.73 | 0.76 | pass (1 open) |
| `bitprod_unrolled_r1_fo4_g0` | C3 unrolled | R1 (0.03125) | 4 | 50 (0.1) | 71 | 748 | 14 | 12 (3/4/5) | 78.12 / 0.013 | 2.19 (457) | 2 | 1.000 | 1.864 | 0.600 | 12.63 | 0.40 | pass (1 open); note: flip-flops: 14 of the 15 declared (synthesis merged equivalent or constant register bits) |
| `bitprod_unrolled_r1_fo4_g0_csd2` | C3 unrolled | R1 (0.03125) | 4 | 50 (0.1) | 85 | 785 | 14 | 16 (3/6/7) | 78.10 / 0.024 | 2.44 (409) | 2 | 1.000 | 1.922 | 0.650 | 12.71 | 0.42 | pass (1 open); note: flip-flops: 14 of the 15 declared (synthesis merged equivalent or constant register bits) |
| `pow2_r1_fo4_f3g0` | B4 unrolled | R1 (0.03125) | 4 | 50 (0.1) | 240 | 1824 | 15 | 32 (4/1/27) | 78.15 / 0.026 | 5.20 (192) | 2 | 1.000 | 4.307 | 2.950 | 13.58 | 0.94 | pass (1 open) |
| `shiftdecay_r1_fo4_k5g5_ceil` | B2 trace update | R1 (0.031749) | 4 | 50 (0.1) | 88 | 832 | 15 | 6 (4/0/2) | 73.94 / 19.460 | 2.88 (347) | 1 | 1.010 | 1.802 | 0.411 | 13.78 | 0.40 | pass (1 open) |
| `lut_r1_fo8` | B1 single-cycle | R1 (0.03125) | 8 | 50 (0.1) | 202 | 1379 | 10 | 38 (3/0/35) | 75.54 / 0.020 | 2.26 (442) | 1 | 1.000 | 3.214 | 2.147 | 10.67 | 0.67 | pass (1 open) |
| `cordic_iter_r1_fo8_m7g2` | C1 iterative | R1 (0.03125) | 8 | 50 (0.1) | 478 | 3618 | 32 | 72 (5/19/48) | 72.56 / 0.113 | 5.66 (177) | 8 | 8.000 | 67.596 | 46.494 | 26.38 | 1.71 | pass (1 open) |
| `cordic_unrolled_r1_fo8_m7g2` | C1 unrolled | R1 (0.03125) | 8 | 50 (0.1) | 425 | 3008 | 19 | 44 (6/1/37) | 74.82 / 0.016 | 12.49 (80) | 2 | 1.000 | 14.903 | 12.919 | 19.84 | 1.40 | pass (1 open) |
| `recode_iter_r1_fo8_g1s8` | C2 iterative | R1 (0.03125) | 8 | 50 (0.1) | 770 | 5325 | 27 | 90 (6/10/74) | 71.49 / 0.134 | 6.89 (145) | 5 | 3.605 | 45.018 | 36.308 | 24.16 | 2.59 | pass (1 open) |
| `bitprod_iter_r1_fo8_g1` | C3 iterative | R1 (0.03125) | 8 | 50 (0.1) | 576 | 4119 | 23 | 72 (6/16/50) | 74.38 / 0.129 | 5.82 (172) | 9 | 9.000 | 76.236 | 56.476 | 21.96 | 1.80 | pass (1 open) |
| `bitprod_unrolled_r1_fo8_g1` | C3 unrolled | R1 (0.03125) | 8 | 50 (0.1) | 435 | 3059 | 19 | 55 (6/2/47) | 77.14 / 0.010 | 11.29 (89) | 2 | 1.000 | 10.122 | 8.155 | 19.67 | 1.37 | pass (1 open) |
| `bitprod_unrolled_r1_fo8_g1_csd3` | C3 unrolled | R1 (0.03125) | 8 | 50 (0.1) | 315 | 2372 | 19 | 48 (6/3/39) | 78.07 / 0.017 | 9.50 (105) | 2 | 1.000 | 6.941 | 4.965 | 19.76 | 1.06 | pass (1 open) |
| `pow2_r1_fo8_f6g0` | B4 unrolled | R1 (0.03125) | 8 | 50 (0.1) | 412 | 2975 | 19 | 55 (6/1/48) | 78.08 / 0.023 | 6.72 (149) | 2 | 1.000 | 8.911 | 6.929 | 19.82 | 1.45 | pass (1 open) |
| `shiftdecay_r1_fo8_k5g5_ceil` | B2 trace update | R1 (0.031749) | 8 | 50 (0.1) | 150 | 1373 | 23 | 13 (6/0/7) | 73.70 / 19.444 | 3.08 (325) | 1 | 1.006 | 3.049 | 0.864 | 21.73 | 0.62 | pass (1 open) |
| `lut_r1_fo12` | B1 single-cycle | R1 (0.03125) | 12 | 50 (0.1) | 378 | 2375 | 14 | 62 (3/0/59) | 74.18 / 0.013 | 3.01 (333) | 1 | 1.000 | 5.813 | 4.544 | 12.69 | 1.02 | pass (1 open) |
| `cordic_iter_r1_fo12_m13g3` | C1 iterative | R1 (0.03125) | 12 | 50 (0.1) | 784 | 5704 | 43 | 128 (14/17/97) | 69.14 / 0.120 | 7.23 (138) | 14 | 14.000 | 185.830 | 125.648 | 42.99 | 2.61 | pass (1 open) |
| `cordic_unrolled_r1_fo12_m13g3` | C1 unrolled | R1 (0.03125) | 12 | 50 (0.1) | 1236 | 8297 | 24 | 143 (5/2/136) | 33.03 / 0.013 | 33.05 (30) | 2 | 1.000 | 93.766 | 91.591 | 21.75 | 3.57 | pass (1 open) |
| `recode_iter_r1_fo12_g1s12` | C2 iterative | R1 (0.03125) | 12 | 50 (0.1) | 1487 | 9921 | 35 | 176 (6/10/160) | 68.32 / 0.122 | 9.00 (111) | 7 | 4.979 | 127.606 | 113.207 | 28.92 | 3.86 | pass (1 open) |
| `bitprod_iter_r1_fo12_g1` | C3 iterative | R1 (0.03125) | 12 | 50 (0.1) | 1079 | 7631 | 29 | 116 (8/14/94) | 71.56 / 0.094 | 7.57 (132) | 10 | 10.000 | 141.102 | 113.070 | 28.03 | 2.76 | pass (1 open) |
| `bitprod_unrolled_r1_fo12_g1` | C3 unrolled | R1 (0.03125) | 12 | 50 (0.1) | 1079 | 7281 | 24 | 124 (5/6/113) | 66.48 / 0.013 | 16.50 (61) | 2 | 1.000 | 32.245 | 30.043 | 22.02 | 3.10 | pass (1 open) |
| `bitprod_unrolled_r1_fo12_g1_csd5` | C3 unrolled | R1 (0.03125) | 12 | 50 (0.1) | 846 | 5749 | 24 | 102 (5/1/96) | 66.31 / 0.016 | 16.93 (59) | 2 | 1.000 | 25.007 | 22.825 | 21.82 | 2.57 | pass (1 open) |
| `shiftdecay_r1_fo12_k5g5_ceil` | B2 trace update | R1 (0.031749) | 12 | 50 (0.1) | 226 | 1924 | 31 | 29 (6/0/23) | 72.40 / 19.383 | 3.87 (259) | 1 | 1.004 | 3.892 | 1.265 | 26.17 | 0.87 | pass (1 open) |
| `lut_r2_fo2` | B1 single-cycle | R2 (0.00097656) | 2 | 20 (0.1) | 21 | 228 | 3 | 6 (4/0/2) | 78.14 / 0.017 | 1.11 (902) | 1 | 1.000 | 0.889 | 0.117 | 7.72 | 0.16 | pass (1 open); note: flip-flops: 3 of the 4 declared (synthesis merged equivalent or constant register bits) |
| `lut_r2_fo4` | B1 single-cycle | R2 (0.00097656) | 4 | 50 (0.1) | 40 | 380 | 5 | 8 (4/0/4) | 77.06 / 0.025 | 1.46 (684) | 1 | 1.000 | 1.061 | 0.201 | 8.60 | 0.23 | pass (1 open); note: flip-flops: 5 of the 6 declared (synthesis merged equivalent or constant register bits) |
| `cordic_iter_r2_fo4_m5g2` | C1 iterative | R2 (0.00097656) | 4 | 50 (0.1) | 214 | 1767 | 19 | 36 (6/12/18) | 76.32 / 0.120 | 4.08 (245) | 6 | 6.000 | 31.167 | 19.153 | 20.02 | 0.80 | pass (1 open) |
| `recode_iter_r2_fo4_g1s4` | C2 iterative | R2 (0.00097656) | 4 | 50 (0.1) | 183 | 1398 | 13 | 24 (4/7/13) | 76.33 / 0.122 | 4.14 (242) | 3 | 1.541 | 4.671 | 2.697 | 12.81 | 0.72 | pass (1 open) |
| `bitprod_unrolled_r2_fo4_g0` | C3 unrolled | R2 (0.00097656) | 4 | 40 (0.1) | 43 | 513 | 10 | 17 (3/8/6) | 78.14 / 0.017 | 2.79 (358) | 2 | 1.000 | 1.343 | 0.278 | 10.65 | 0.31 | pass (1 open); note: flip-flops: 10 of the 16 declared (synthesis merged equivalent or constant register bits) |
| `lut_r2_fo8` | B1 single-cycle | R2 (0.00097656) | 8 | 50 (0.1) | 164 | 1115 | 9 | 27 (4/0/23) | 75.89 / 0.013 | 2.16 (463) | 1 | 1.000 | 2.029 | 0.967 | 10.62 | 0.56 | pass (1 open); note: flip-flops: 9 of the 10 declared (synthesis merged equivalent or constant register bits) |
| `cordic_iter_r2_fo8_m9g4` | C1 iterative | R2 (0.00097656) | 8 | 50 (0.1) | 460 | 3551 | 32 | 90 (5/20/65) | 74.70 / 0.087 | 6.24 (160) | 10 | 10.000 | 95.158 | 68.616 | 26.54 | 1.54 | pass (1 open) |
| `recode_iter_r2_fo8_g1s8` | C2 iterative | R2 (0.00097656) | 8 | 50 (0.1) | 596 | 4178 | 21 | 78 (8/8/62) | 74.16 / 0.140 | 6.07 (165) | 5 | 2.197 | 21.165 | 16.288 | 22.20 | 1.84 | pass (1 open) |
| `bitprod_unrolled_r2_fo8_g1` | C3 unrolled | R2 (0.00097656) | 8 | 50 (0.1) | 408 | 2905 | 19 | 46 (6/3/37) | 77.24 / 0.019 | 11.28 (89) | 2 | 1.000 | 6.288 | 4.314 | 19.74 | 1.35 | pass (1 open); note: flip-flops: 19 of the 20 declared (synthesis merged equivalent or constant register bits) |
| `lut_r3_fo8` | B1 single-cycle | R3 (0.0039062) | 8 | 40 (0.1) | 470 | 2765 | 10 | 75 (3/0/72) | 72.09 / 0.017 | 4.06 (246) | 1 | 1.000 | 7.435 | 6.348 | 10.87 | 1.24 | pass (1 open) |
| `cordic_iter_r3_fo8_m9g4` | C1 iterative | R3 (0.0039062) | 8 | 50 (0.1) | 622 | 4617 | 37 | 111 (12/22/77) | 72.38 / 0.113 | 6.36 (157) | 10 | 10.000 | 110.236 | 72.074 | 38.16 | 2.00 | pass (1 open) |
| `cordic_unrolled_r3_fo8_m9g4` | C1 unrolled | R3 (0.0039062) | 8 | 50 (0.1) | 707 | 4857 | 22 | 80 (7/2/71) | 54.50 / 0.015 | 22.14 (45) | 2 | 1.000 | 35.852 | 33.642 | 22.10 | 2.09 | pass (1 open) |
| `recode_iter_r3_fo8_g1s8` | C2 iterative | R3 (0.0039062) | 8 | 50 (0.1) | 837 | 5575 | 27 | 105 (6/4/95) | 71.95 / 0.098 | 6.74 (148) | 6 | 3.381 | 41.578 | 33.374 | 24.26 | 2.35 | pass (1 open) |
| `bitprod_iter_r3_fo8_g1` | C3 iterative | R3 (0.0039062) | 8 | 50 (0.1) | 619 | 4436 | 27 | 91 (6/22/63) | 73.57 / 0.130 | 6.70 (149) | 12 | 12.000 | 114.932 | 85.423 | 24.59 | 1.96 | pass (1 open) |
| `bitprod_unrolled_r3_fo8_g1_tail4` | C3 unrolled | R3 (0.0039062) | 8 | 50 (0.1) | 440 | 3120 | 22 | 52 (7/0/45) | 77.55 / 0.018 | 10.59 (94) | 2 | 1.000 | 8.045 | 5.827 | 22.18 | 1.35 | pass (1 open) |
| `cordic_iter_r3_fo12_m13g5` | C1 iterative | R3 (0.00024414) | 12 | 50 (0.1) | 899 | 6538 | 46 | 143 (11/27/105) | 69.06 / 0.114 | 7.29 (137) | 14 | 14.000 | 198.127 | 137.947 | 42.99 | 2.97 | pass (1 open) |
| `cordic_unrolled_r3_fo12_m13g5` | C1 unrolled | R3 (0.00024414) | 12 | 50 (0.1) | 1633 | 10603 | 30 | 165 (7/3/155) | 27.43 / 0.016 | 36.01 (28) | 2 | 1.000 | 131.241 | 128.642 | 26.00 | 4.65 | pass (1 open) |
| `recode_iter_r3_fo12_g2s13` | C2 iterative | R3 (0.00024414) | 12 | 50 (0.1) | 1687 | 11410 | 36 | 187 (5/10/172) | 66.06 / 0.115 | 8.81 (114) | 8 | 5.401 | 147.439 | 131.949 | 28.68 | 5.33 | pass (1 open) |
| `bitprod_iter_r3_fo12_g2` | C3 iterative | R3 (0.00024414) | 12 | 50 (0.1) | 1287 | 9076 | 36 | 132 (5/23/104) | 71.90 / 0.153 | 7.78 (129) | 16 | 16.000 | 285.237 | 237.635 | 29.75 | 3.45 | pass (1 open) |
| `bitprod_unrolled_r3_fo12_g2_tail6` | C3 unrolled | R3 (0.00024414) | 12 | 50 (0.1) | 2142 | 14162 | 30 | 206 (7/1/198) | 44.76 / 0.018 | 26.87 (37) | 2 | 1.000 | 96.443 | 93.629 | 28.14 | 5.83 | pass (1 open) |
| `tracemul_mul_fo4` | MUL unrolled | MUL (-) | 4 | 50 (0.1) | 281 | 2256 | 25 | 30 (8/2/20) | 77.75 / 0.014 | 4.56 (219) | 2 | 1.000 | 4.335 | 1.940 | 23.95 | 1.04 | pass (1 open) |
| `tracemul_mul_fo8` | MUL unrolled | MUL (-) | 8 | 50 (0.1) | 704 | 5286 | 37 | 80 (12/8/60) | 77.77 / 0.013 | 6.15 (163) | 2 | 1.000 | 10.723 | 6.755 | 39.67 | 2.34 | pass (1 open) |

Without a result: `pow2_r1_fo12_f11g0`
