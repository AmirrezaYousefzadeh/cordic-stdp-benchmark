# Survey extraction, part 2: CORDIC inside neuron, synapse or glia dynamics (11 papers)

Extracted on 2026-12-04 from the PDFs in `references/`. One record per paper is in `survey/works/<key>.json`;
every number there carries its PDF page. Page numbers below are PDF page numbers.
None of the 11 papers contains a learning rule, a public dataset or released code. All 11 belong to the group
"neuron".

## (a) Overview table

| key | year, venue | model | where CORDIC is used | functions | algorithm as described | platform | main reported numbers (scope) | demonstrated application |
|---|---|---|---|---|---|---|---|---|
| `bonabi2014hh` | 2014, Front. Neurosci. 8:379 | reduced Traub-Miles HH, 150 neurons in 2 mini-columns (10 physical neuron circuits, time-multiplexed 15x) | exp in the rate functions alpha/beta; tanh of the synapse via exp and a divider | exp (fractional part only) | hyperbolic iteration quoted; mode, iterations, word length not stated; integer part of the exponent from a LUT, then one multiplication | table heading "Virtex-7 xq7k410t-2I-rf676"; synthesis and bit-level simulation only | whole network: 86032 LUTs, 50228 slice registers, 1112 DSP blocks, 14 BRAM, 63.386 MHz; no power | competition between two cortical mini-columns; firing rates 26/30/16 Hz |
| `khoyratee2019hh` | 2019, Front. Neurosci. 13:377 | HH with Pospischil parameters (FS, RS, IB, LTS), 4 synapse types, OU noise | x_inf = a1 tanh(.) + d1 and tau_x = a2/cosh(.) + d2 of every gating variable (refitted model) | sinh, cosh; tanh = sinh/cosh with a non-restoring divider | hyperbolic, no equations; several stages per clock cycle, 3 cycles; one tanh unit and one cosh unit shared by all channels and neurons | Kintex-7 xc7k325tffg900 (Genesys 2), 100 MHz | one core = 500 neurons + N^2 synapses + noise: 5,551 LUT, 2,360 FF, 28 DSP; 80 ns per channel; real time at dt = 2^-5 ms; no power | real-time biomimetic network for bio-hybrid experiments (16-neuron demo) |
| `hao2019purkinje` | 2019, Front. Neurosci. 13:1078 | HH-type cerebellar Purkinje cell, 5 currents, 1 cell | exp and division of 9 voltage-dependent functions; multiplications by shift multipliers, not CORDIC | exp, division | unified CORDIC; hyperbolic for exp (single-variable form), linear for division; 10 iterations for exp, 12 or 20 for division; unrolled; range extension e^theta = 2^A e^(b ln2); 15 fractional bits | Stratix III EP3SL340H1152C2 (LaCSNN), Quartus II | whole cell: 43,543 LEs, 468 registers, 0 DSP, 0 memory bits, 53.44 MHz, 445.91 mW (original: 1,821 LEs, 236 DSP, 307,200 bits, 28.15 MHz, 275.40 mW). Units: CORDIC exp 644 LEs, 565 reg, 120.45 MHz; CORDIC division 1,222 LEs, 537 reg, 73.44 MHz; 14-bit shift multiplier 303 LEs, 195.92 MHz | firing modes of a Purkinje cell on an oscilloscope |
| `yang2019retina` | 2019, IEEE EMBS NER (conference) | HH-type, 96-neuron three-layer retina | "nonlinear functions" and multiplications, not located further | stated: hyperbolic, exp, multiplication, division, square root | generalised CORDIC equations only; iterations, word length, range handling not stated | Cyclone IV EP4CE115 ("DE-II" board) | whole network: 30152 combinational functions, 5276 registers, 2332 memory bits, 0 multipliers; no fmax, no power | camera-driven retina, ganglion-cell spikes on an oscilloscope |
| `hao2021cpg` | 2021, Neurocomputing 423 | respiratory CPG, 4 activity-based conductance neurons | exp, cosh and division of 6 voltage-dependent functions; multiplications by shift multipliers | exp, cosh, division | unified CORDIC, hyperbolic for exp/cosh (single-variable form for exp), linear for division; 10 and 20 iterations; unrolled; range extension e^theta = 2^Q e^gamma | Stratix III EP3SL340 (LaCSNN), VHDL | whole network: 43,952 LEs, 2752 registers, 0 DSP, 0 memory bits, 54.99 MHz (original: 4147 LEs, 514 DSP, 260,096 bits, 28.47 MHz); 329.43 mW; one 2.5 s cycle in < 0.1 s | three-phase respiratory rhythm on an oscilloscope |
| `seyedbarhagh2023dbs` | 2023, IEEE Trans. Med. Robot. Bionics 5(3) | astrocyte Ca2+ wave model with amyloid-beta + LIF neurons + synapses, closed-loop stimulator | every variable multiplication and division (Hill functions G1..G6, flux products) | multiplication, division | linear CORDIC ("linear vectoring" for both), n = 20, pipelined with a register per stage, 40-bit fixed point (16.24) | "Xilinx Virtex-7" (part not given), ISE | ICW unit: 885 slice regs, 1051 LUTs, 0 DSP, 214.76 MHz, 396 mW (XPower); whole stimulator: 1465 regs, 2089 LUTs, 0 DSP, 194.11 MHz (original: 3919, 4592, 80 DSP, 52.25 MHz) | emulated deep-brain stimulation for Alzheimer's disease |
| `abdelhafez2024wilson` | 2024, IEEE Access 12 | memristive Wilson neuron, 1 neuron | four cosh terms that replace two products of state variables (AMW1 model) | cosh | none given; the word CORDIC occurs twice; cosh blocks are not described | Virtex-5 XC5VLX20T | one neuron (AMW1): LUTs printed "6.19" (4.9 %), 322 slice registers, 0 DSP48E, 116.63 MHz (original: 361 LUTs, 14 DSP48E, 139.06 MHz); no power | tonic spiking on an oscilloscope |
| `nazari2024hr` | 2024, Sci. Rep. 14:3833 | Hindmarsh-Rose, 1 neuron (1000-neuron and image networks simulated) | X^2 (one multiplier) and X^3 (two multipliers) | multiplication (square, cube) | linear rotation, iterative, 11 iterations (31 clock cycles per square), 15-bit words, input pre-scaling for the range | FPGA not named; Xilinx ISE | one neuron: 285 slice flip-flops, 224 4-input LUTs, 0 multipliers, 110 MHz (original: 852 FF, 268 LUT, 8 multipliers, 25 MHz); no power | simulated spiking logic gates, edge detection, magnification, noise removal (PSNR 34.1 and 36.8 dB) |
| `chen2026rulkov` | 2026 (online Dec 2025), IEEE TCAS-II 73(3) | Rulkov map, 1, 2 and 10 (time-multiplexed) neurons | six exponentials of a three-segment dual-exponential fit that replaces the divider, bursting mode only | sinh + cosh = exp | vendor "CORDIC IP Hyperbolic" core, "15-stage"; no configuration; 21-bit fixed point (5.15) | "Xilinx Virtex-4" (part not given) | one neuron: 367 slices, 856 FF, 943 LUT4, 0 DSP48, 0 RAMB16, 276.9 MHz, 25 cycles per update, 11.08 MSPS (original: 727 slices, 13 DSP48, 217.387 MHz); 105.39 mW (source not stated) | spiking and bursting patterns |
| `zakaleh2026fhn` | 2026 (early access), IEEE Embedded Syst. Lett. | FitzHugh-Nagumo, 1 neuron | 4 sinh(0.75 v), which replaces the cubic term | sinh | hyperbolic rotation, pseudocode given; range extended by a second set of initial values; iteration count not stated ("8-bit precision"); 9 fractional bits | Zynq xc7z100 | one neuron: 138 LUTs, 116 FFs, 398 MHz, 22.6 ns latency, 12.05 mW (source not stated) | FHN dynamics (traces, phase portraits) |
| `haghiri2026hra` | 2026, IEEE Trans. Instrum. Meas. 75 | Hindmarsh-Rose with memristive autapse, 1 neuron | cos/sin of sinusoidal fits that replace X^2 and X^3; the model's own sin(U) and cos(U)X become linear functions | sin, cos | vendor "CORDIC IP Core"; no configuration; 36-bit internal words | Spartan-3 XC3S50 (board), Virtex-5 (synthesis) | one neuron, Virtex-5: 408 slice LUTs, 567 slice registers, 0 DSP48E, 403.299 MHz, 40 cycles per update, 112 mW (source not stated); Spartan-3: 323 slices, 403 LUT4, 174.084 MHz | excitability index with automatic adjustment of the autapse gain |

## (b) Corrections to the earlier notes (`claude_toughts.md`, section 5.3)

1. **Hao 2021 (respiratory CPG).** The note lists "exp, cosh, tanh, division". No tanh is computed; tanh^-1(2^-i)
   is only the angle constant. The functions are exp, cosh and division. Multiplication appears in the paper's
   Table 2 as a CORDIC operation, but the hardware uses shift multipliers (p. 8).
2. **Seyedbarhagh 2023 (neuro-glial).** "mult/div, nonlinear functions" should read: linear CORDIC for
   multiplication and division only. The nonlinear (Hill) functions are built from these. No exponential or
   hyperbolic CORDIC is used. The Virtex-7 part number is not given.
3. **Yang 2019 (retina).** "hyperbolic/exp" is narrower than the paper. It names hyperbolic and exponential
   functions, multiplications, divisions and square roots in one general sentence and never says which term uses
   which mode (p. 3).
4. **Abdel-Hafez 2024 (memristive Wilson).** "cosh (hybrid with piecewise linear)" is right, but the paper
   contains no CORDIC algorithm at all. The word occurs twice (abstract, Section VI) and the cosh block is a box.
5. **Chen 2026 (Rulkov).** "exponential binary power" is the paper's name for a three-segment fit
   a e^(bx) + c e^(dx) of the reciprocal term. The CORDIC is a vendor hyperbolic IP core whose sinh and cosh
   outputs are added to give exp. The issue is March 2026; the publication date is 26 December 2025.
6. **Bonabi 2014 (HH network).** The function entry is right; tanh for the synapse is also derived from the
   same exp unit with a divider. The platform is printed as "Virtex-7 xq7k410t-2I-rf676"; that part number is a
   Kintex-7 by Xilinx naming. The first author's family name is "Yaghini Bonabi" in the paper's citation line.
7. **Khoyratee 2019 (HH).** "exp, tanh" should read "tanh and cosh". The paper refits the gating functions so
   that no exponential is needed; e^x = cosh x + sinh x is only mentioned (Eq. 27). tanh is sinh/cosh with a
   non-restoring divider.
8. **Hao 2019 (Purkinje).** The note is right. Add: division iterations are given as 12 (p. 5) and as 20
   (p. 7, 12); this is the only paper of the 11 with unit-level resource numbers (its Table 5).
9. **Zakaleh 2026 (FitzHugh-Nagumo).** The note is right (device xc7z100). The PDF is the accepted author's
   version without volume or page numbers.
10. **Haghiri 2026 (Hindmarsh-Rose).** The model is Hindmarsh-Rose with a memristive autapse. sin/cos come from
    a vendor CORDIC IP core and are used to form X^2 and X^3; the model's own sin and cos terms are linearised.
    The Spartan-3 is the board; the Virtex-5 numbers are synthesis results.
11. **Nazari 2024 (Hindmarsh-Rose).** "Xilinx" is an inference from the tool name ISE; the paper names no FPGA
    device or family. The CORDIC is iterative with 11 iterations. The image-processing results are simulations.
12. The columns "learning: no" and "dataset: no" are confirmed for all 11 papers.

## (c) What a survey author must know before citing these papers

**What "CORDIC" means differs from paper to paper.**
- Own design, fully described enough to rebuild with assumptions: `hao2019purkinje`, `hao2021cpg` (unrolled,
  hyperbolic exp/cosh and linear division), `seyedbarhagh2023dbs` (pipelined linear), `nazari2024hr` (iterative
  linear multiplier), `zakaleh2026fhn` (hyperbolic sinh with pseudocode).
- Own design, only named: `bonabi2014hh`, `yang2019retina`, `khoyratee2019hh`.
- Vendor IP core with no configuration: `chen2026rulkov`, `haghiri2026hra`.
- Label without any algorithm: `abdelhafez2024wilson`.

**Roles of CORDIC.** exp for sigmoidal rate functions (Bonabi, Hao 2019, Hao 2021, Chen), tanh/cosh
(Khoyratee, Abdel-Hafez), sinh as a substitute for a cubic (Zakaleh), sin/cos as a substitute for polynomials
(Haghiri), plain multiplication or division (Seyedbarhagh, Nazari, the division units of the two Hao papers).
In six papers (Seyedbarhagh, Nazari, Chen, Abdel-Hafez, Zakaleh, Haghiri) the CORDIC unit stands in for a
multiplier, a divider or a polynomial term, not for a transcendental function of the original model.

**Numbers are not comparable across papers.**
- Scope differs: one unit (only Hao 2019), one neuron, or a whole network with controller and I/O.
- Devices range from Spartan-3 and Virtex-4 to Zynq-7000; logic is counted in LEs, slices, 4-input or 6-input LUTs.
- All frequencies are tool estimates of the maximum frequency ("synthesized frequency"); only Khoyratee states an
  operating clock (100 MHz).
- Power is given in six papers (329.43, 396, 445.91, 105.39, 12.05, 112 mW). None is measured. Only Seyedbarhagh
  names the tool (XPower Analyzer); none says whether static power is included. In Hao 2019 the three unit-level
  values lie within 6.2 mW of each other around 159 mW, which shows a common device-level term.
- Energy per operation or per spike is reported nowhere.

**The baseline is always the authors' own "original model" with DSP multipliers.** The gain claimed is the
removal of DSP blocks and memory. Where logic elements are reported, logic grows: 4147 to 43,952 LEs
(Hao 2021) and 1,821 to 43,543 LEs (Hao 2019). In Abdel-Hafez the cosh-based model is slower than the
multiplier-based one (116.63 against 139.06 MHz). No paper compares CORDIC with a LUT or a piecewise-linear
unit at equal accuracy on the same device. Abdel-Hafez comes closest: its piecewise-linear-only model on the
same FPGA is faster (223.4 MHz) and uses more LUTs (1333), at a higher reported error. Nazari compares accuracy
with a LUT-based model from another paper.

**Fidelity figures are mostly software, model against model.** RMSE, MAE and correlation compare a
floating-point or MATLAB version of the approximated model with the original model. Hardware output is shown as
oscilloscope photographs. Unit-level error of the CORDIC function itself is given only by Hao 2019 (Table 2),
Hao 2021 (Table 3) and Seyedbarhagh (Table III).

**Internal inconsistencies that affect a citation** (arithmetic and pages are in the JSON records):
- Hao 2021 and Zakaleh 2026 use the hyperbolic range 1.1182 together with the gain constant 1.2051. The range
  holds only with repeated iterations (4, 13, ...); the constant belongs to the sequence without repeats (range
  1.0555).
- Hao 2021: the text gives dt = 0.02 ms; the shift constants in its Fig. 6 correspond to about 1 ms.
- Hao 2019: division iterations 12 or 20; the whole cell has fewer registers (468) than one CORDIC unit (565).
- Chen 2026: the fitted coefficients reproduce 0.01/(1 - x); two coefficients (2.8e-8, 1.3e-18) are below the
  resolution of the stated 21-bit format; the text says three CORDIC cores, the figure shows one; the "30 %"
  resource reduction does not follow from its tables.
- Abdel-Hafez 2024: RMSE and NRMSE in its Table 2 do not fit the stated definition; one LUT count is printed as
  "6.19".
- Haghiri 2026: MAE exceeds RMSE in all 18 rows of its Table V; the headline "RMSE 0.001, 99 %" is better than
  its own averages (0.0083, 94.5 %); the baseline does not fit the Spartan-3 it is compared on (548 % of the
  slices).
- Nazari 2024: the text claims the highest frequency, its Table 2 lists another design at 139 MHz; correlation at
  high input current is lower than that of the LUT model it is compared with.
- Khoyratee 2019: 25,000 synapses in the abstract, N^2 = 250,000 in Table 5.
- Seyedbarhagh 2023: multiplication is attributed to the vectoring iteration, which gives a quotient.
- Yang 2019: 18 bipolar cells against 12 + 8; a calcium current in the hardware that is absent from the model.

**Aggregate metrics to avoid quoting.** "Overall saving" (Abdel-Hafez), "HR/FR" (Chen) and "ARU/EM" (Haghiri)
add or average utilisation percentages of unlike resources, including I/O pins and clock buffers.

**Numbers travel between papers.** Khoyratee's Table 5 lists Bonabi's 30,528 LUT-FF pairs as flip-flops (Bonabi
reports 50228 slice registers). Chen and Haghiri quote Nazari correctly (285 flip-flops, 224 LUTs, 110 MHz).
Zakaleh's comparison table mixes reported and estimated latencies.

**"Real time" and "implemented" need care.** Bonabi and Nazari give synthesis or simulation results only.
Hao 2021 runs more than 25 times faster than real time (2.5 s of model time in less than 0.1 s). The 1000-neuron capacity in Haghiri and the "11 units per core" in
Chen are calculations. The 15,000-neuron figure in Khoyratee is 30 times one core; the paper does not say that
it was built.

**Items that rest on knowledge outside the PDFs (to verify before printing).**
- Yang 2019: the "Total" column of its Table I (39600 logic elements) looks like an EP4CE40, not the EP4CE115
  named in the text.
- Bonabi 2014: "xq7k410t" is a Kintex-7 part number under a "Virtex-7" heading.

**CORDIC neuron works cited in these papers but not in the local collection** (candidates for the survey):
Heidarpour, Ahmadi, Rashidzadeh, TCAS-I 2016 (adaptive exponential IF); Elnabawy et al., IEEE NEWCAS 2018
(Izhikevich); Heidarpur et al., TBioCAS 2020 ("CORDIC-astrocyte"); Seyedbarhagh et al., MWSCAS 2021 (Ca2+
oscillation); Leigh, Heidarpur, Mirhassani, PRIME 2022 (FHN) and TVLSI 2023 (HH); Haghiri et al., IEEE TETCI
2024 (FHN); Heidarpur, Ahmadi, Ahmadi, Front. Neurosci. 2024 (Izhikevich). The reference details are in the
field `cited_cordic_neuro_works_not_in_collection` of the records.

**Bibliographic details.** Hao 2021: Neurocomputing 423 (2021) 373-388, online 11 November 2020. Chen: TCAS-II
vol. 73, no. 3, March 2026, pp. 298-302. Haghiri: IEEE TIM vol. 75, 2026, Art. no. 4003615. Zakaleh: IEEE
Embedded Systems Letters, early access, DOI 10.1109/LES.2026.3710888, no volume or pages on the PDF.
Yang 2019: no DOI is printed on the paper.

**Extraction limits.** All papers were read page by page as images, with tables checked against the extracted
text or zoomed crops. Exception: for `nazari2024hr` pages 2-5 and 14-15 were read as images and the remaining
pages (validation plots, applications, references) from the extracted text only.

## Fields that could not be filled

| key | not stated in the paper |
|---|---|
| `bonabi2014hh` | iterations, word length, CORDIC mode and architecture, time step, latency, power, energy, unit error, code |
| `khoyratee2019hh` | iterations, CORDIC word length, range extension, maximum frequency, power, energy, unit error, code |
| `hao2019purkinje` | operating clock, latency, energy, source of the power figures, code |
| `yang2019retina` | DOI, iterations, word length, range extension, fmax, latency, power, energy, error metrics, baselines, code |
| `hao2021cpg` | total word lengths, operating clock, source of the power figure, energy, code |
| `seyedbarhagh2023dbs` | FPGA part number, range handling, latency, power of the whole stimulator, energy, code |
| `abdelhafez2024wilson` | algorithm, iterations, range extension, architecture of the cosh unit, time step, latency, power, energy, code |
| `nazari2024hr` | FPGA device, fixed-point split, power, energy, unit error, code |
| `chen2026rulkov` | FPGA part number, CORDIC configuration and range handling, source of the power figure, energy, unit error, code |
| `zakaleh2026fhn` | volume/issue/pages, iteration count, CORDIC architecture, source of the power figure, energy, CORDIC unit error, code |
| `haghiri2026hra` | Virtex-5 part number, CORDIC configuration and iterations, range extension, source of the power figure, energy, unit error, code |
