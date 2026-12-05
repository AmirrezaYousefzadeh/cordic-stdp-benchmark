# Survey extraction, part 1: CORDIC in learning rules (10 papers)

Extraction date: 2026-12-04. Source: the PDFs in `references/` only (no internet, no contact with authors).
One record per paper is in `survey/works/<key>.json`; every number there carries its PDF page.
"Not stated" means that the PDF does not give the item. Page numbers below are PDF pages.
Two float64 re-computations by the extraction agent are used and are always marked as such
(Wu 2021 Algorithm 1; Bahrami 2024 Algorithms 1 to 3). They are not statements of the papers.

## (a) Summary table

| key | year, venue, type | neuron model; learning rule | where CORDIC is used | functions | algorithm (as stated; what it is) | platform | main reported numbers (scope) | task and accuracy (how obtained) |
|---|---|---|---|---|---|---|---|---|
| `wu2021fast` | 2021, IEEE TCAS-I 68(6), journal | LIF (decay constant in a register); Diehl-Cook exponential weight-dependent STDP, dw = eta (x_pre e^(-beta w) - x_tar e^(-beta (w_max - w))), trace = spike counter without decay | the two weight-dependence exponentials of the rule; two units per synapse | exp (cosh + sinh) | hyperbolic, rotation mode; baseline is conventional CORDIC, proposed is angle recoding with a scale multiplication per iteration (from the authors' 2018 paper); iterative | Xilinx Zynq (xc7z035 in text, XC7Z030 in Table IV caption); tool not stated | 8-bit fast CORDIC: 533 LUT, 178 reg, 3 DSP per synapse module; 14x10 array 78,053 LUT, 23,320 reg, 430 DSP; 301.8 MHz; 30.2 ns/SOP and 6.1 ms/image at fmax; 176.6 pJ/SOP at 100 MHz (module-level simulation); 6.646 mJ/image. Average iterations 4.18 (8-bit). Mean abs. error 1.05E-02 (8-bit), 8.51E-05 (16-bit) on (-1, 1) | MNIST, 784-N-N. N = 100: exact 82.9%, 8-bit fast 83.4%, 8-bit conventional 83.0%, 8-bit Heidarpur 82.7%, 2^x 73.6%, 6-bit fast 80.8% (software simulation with a CORDIC model; nothing measured on the FPGA) |
| `sheng2024async` | 2024, IEEE APCCAS, conference (5 p.) | LIF with synaptic current (Euler); pair-based STDP, A+ exp(-dT/tau+), -A- exp(dT/tau-); no parameter values | the STDP exponential | exp | mode not stated (figure shows cosh/sinh; kernel has a "LUT of atan2" and a pre-rotation block); 8 iterations on a ring of 4 dual-rail asynchronous stages | Xilinx Zynq-7000 XC7Z020-CLG484 (Zedboard); tool not stated | no resource counts. "Max speed" 285 MHz; average SOP duration 112.81 ns; 29 mW at 50 MHz (scope and method not stated); mean abs. error 5.502e-5 with (8,16) bits (range not stated); ERRT 35% | MNIST, 784-10-10. "approximately 95%" stated three times; no experiment, table or figure for it |
| `bahrami2024spatial` | 2024, Scientific Reports 14:3388, journal | LIF pyramidal neurons and interneurons with AMPA/GABA dynamics (software); Spatial-Pow-STDP, dw = e^(r/Ds) eta (x_pre - x_tar)(w_max - w)^mu | the power term (w_max - w)^mu as exp(mu ln(.)); the distance factor e^(r/Ds) is said to use the Exp unit | exp, ln, pow (fixed exponent); a square inside Ln | called Exp/Ln/Pow CORDIC; not a rotation: products (or divisions) by stored exp(2^-i) constants chosen by input bits, plus a polynomial tail and range reduction by e; unrolled, single cycle | Xilinx Zynq xc7z030fbg484-3; ISE 14.7; XPower Analyzer | one unit each: Exp (4 it., 11 bit) 370 LUT, 0 reg, 769 MHz, avg. rel. error 5.67e-3; Ln (5 it., 16 bit) 2393 LUT, 320 reg, 771 MHz, 4.09e-4; Pow (9 it.) 2876 LUT, 324 reg, 685 MHz, 6.93e-3; learning block 2966 LUT, 357 reg, 1 DSP, 776 MHz. Total power 0.146 to 0.155 W at max speed, 0.141 to 0.142 W at 100 MHz (tool estimate). Network not in hardware | MNIST 97.5% (CORDIC-based 97.47%), EMNIST digits 97.6% (97.59%), EMNIST letters 93.4% (93.4%), CIFAR10 93% (92.96%); 5000-neuron network in software; method of the "CORDIC based" figures not described |
| `heidarpur2019cordic` | 2019, IEEE TCAS-I 66(7), journal | Izhikevich (Euler, fixed point); pair-based STDP, tau = 20 ms, A+ = 2, A- = 4, spike history in 41-bit shift registers | (1) neuron: v^2; (2) learning: the STDP exponential | square; exp on (-1, 0) | square: linear CORDIC rotation (a signed-digit shift-and-add multiplier; mode not named in the paper). exp: product of stored constants chosen by the bits of the input (not a rotation); iterative | Xilinx Spartan-6 XC6SLX75; ISE XST; XPower Analyzer | one neuron (IZHCOR6): 410 LUT, 229 reg, 0 DSP, 183.4 MHz (area goal); 469 LUT, 280 reg, 212.8 MHz (speed goal). 20-1 network with STDP: 10,376 LUT, 7,088 reg, 84.1 MHz; with 2^x instead of exp: 10,234 LUT, 7,047 reg, 84.5 MHz. Neuron power 71 mW versus 73 mW with DSP multipliers at 40 MHz (tool estimate with VCD). Exp NRMSD 2.38e-3 (n = 8) | no dataset; 20-1 network, bimodal weight distribution in simulation and on FPGA |
| `wang2026adaptive` | 2026, Int. J. Circuit Theory and Applications 54:4046-4064, journal | Izhikevich (Euler, dt = 1 ms, 16 bit); pair-based STDP, tau = 20 ms, A+ = 0.25, A- = 0.5, w in 0 to 10 | (1) neuron: v^2; (2) learning: the STDP exponential, table addressed by the time difference | square; exp | "adaptive CORDIC": table-driven angle recoding with early stop in a two-stage pipeline. Square: signed-digit shift-and-add (linear family). Exp: cross-coupled x/y updates, result (x + y) times a scale (hyperbolic form). Tables and iteration counts not given | "16-nm ALINX AXU3EG-SFVC784-1-i"; Vivado | one neuron: 235 reg, 401 LUT, 434.7 MHz, 4.7 mW at 100 MHz, 118.8 ns (no TDM); 199 reg, 336 LUT, 418.1 MHz, 4.6 mW, 74 ns (TDM). 20-1 STDP network: 4034 reg, 8076 LUT, 287.2 MHz (no TDM); 3844 reg, 7242 LUT, 243 MHz (TDM). 225 pJ/SOP at 100 MHz (derivation not given). Power method not stated | 20-1 network: bimodal weights on FPGA. MNIST, Diehl-Cook 784-400-400, 10,000 samples: float 91.51%; adaptive CORDIC 87.75 / 90.02 / 91.43% and traditional CORDIC 84.37 / 87.11 / 89.26% at 6 / 8 / 10 bits (not on hardware; simulator not stated) |
| `wu2025hybrid` | 2025, IEEE ISCAS, conference (5 p.) | "second-order neuron model" (no equations); pair and triplet STDP, all-to-all and nearest-neighbor | "exponent generator" for the entries e^(ln A - i dt1/tau1 - j dt2/tau2); a global CORDIC module is also shared with the SNN layers and the Poisson encoder | exp | not specified (cites the authors' "on-the-fly CORDIC"; figure shows an x/y/z cell with a tan^-1(2^-i) table); LUT and PWL named as alternatives | Xilinx XA Spartan-7; part and tool not stated | 42 LUT, 20 FF, 250 MHz, 0.101 W for the STDP architecture (whether the CORDIC is included is not stated) | hippocampal plasticity data: NMSE 1.93 (triplet), 8.74 (pair). MNIST: 92.34% (triplet A-A), 90.83% (pair A-A), 90.61% (triplet N-N), 88.68% (pair N-N), five trials; network size and method not stated |
| `udeji2022addition` | 2022, IEEE SOCC, conference (6 p.) | Izhikevich; backpropagation-type weight update trained in software (no STDP) | neuron: the 0.04 v^2 term | multiplication / square | called "addition-based CORDIC"; described only as the binary expansion of the operands, i.e. shift-and-add multiplication | NEXYS 4 board (part not stated); Vivado 2019.2; XPower Analyzer | per neuron: 140 LUT, 45 FF, 0 DSP (CORDIC) versus 118 LUT, 37 FF, 3 DSP; "energy" 4 W versus 7.46 W per neuron (tool estimate; see text); clock 150 MHz | MNIST: 97.3% training, 95% test, 50 epochs (software on a workstation; network size not stated) |
| `kumar2026relance` | 2026, IEEE TVLSI 34(6), brief (5 p.) | Hodgkin-Huxley; no learning hardware ("STDP-trained" weights, not described) | neuron: products of the current and gating equations, divisions and exponentials of the rate functions | exp, multiplication, division | "specialized CORDIC units dedicated to either linear or hyperbolic modes"; 8 / 10 / 11 iterations for exp / mult / div; pipelined; no equations | Xilinx VC707; tool not stated | one neuron: 1770 LUT, 862 FF, delay 1.41 ns; 64-neuron pool: 118.6 K LUT, 57.8 K FF, latency 5.04 (ns in table, ms in text); 26.34 mW; 12.69 GOPS; 26.324 mJ per inference. NRMSE 0.13, NRMSD 0.34, ERRT 0.32, CORR 93.81% | MNIST: "0.35% accuracy degradation"; absolute accuracy and baseline not stated |
| `huo2026anpot` | 2026, IEEE ISSCC (paper 36.4), conference digest | LIF neurons, three recurrent layers; on-chip STDP with dopamine regulation, dW = eta (t_pre exp(-(w - w_min)) - t_post exp(-(w_max - w))) alpha | weight-update circuit: a CORDIC operator split into reusable sub-operators | exp, logarithm; sub-operators give add, subtract, multiply, divide, compare | "CORDIC operator" with x, y, z paths, a LUT and a termination test; coordinate system, iterations and word length not stated; asynchronous (click elements) | ASIC, TSMC ULL 22 nm, core 2.0 x 1.2 mm2, 125 kB memory | chip, measured: 0.32 to 1.02 mW at 10 MHz, 0.7 V; 0.46 pJ/SOP peak; 0.17 nW/synapse; 8 to 35 nJ per learning step. Weight update: 23 to 7 cycles, 12.1 to 4.6 nW with the proposed scheme | breath-sample diagnosis at three hospitals: 97.7%, 94.0%, 96.4%; 10-class VOCs 100%; 20-class VOCs 87% (chip measurements, on-chip learning) |
| `zhang2020lowcost` | 2020, Neurocomputing 382, journal | LIF with double-exponential kernel; tempotron with momentum, on-chip, shifts instead of multiplications | CORDIC is only the comparison for the kernel function; the paper's kernel is a look-up table in logic | (baseline) the kernel e^(-t/tau_m) - e^(-t/tau_s) | CORDIC baseline not described. Own method: combinational look-up for the integer inputs 0 to 100 | Xilinx "Vertix-7" board; part and tool not stated | kernel: 57 LUT, 1 cycle, 2.1 ns, 480 MHz (look-up) versus 831 LUT, 16 cycles, 64 ns, 250 MHz (CORDIC); max abs. error of the look-up < 0.6e-4. Whole network (48-3, 144 synapses): 13,862 LUT, 5487 reg, 144 DSP, 178 MHz; 0.576 us per sample. No power | dominant colour of 1000 pixel samples (800 train, 200 test): about 96% (on FPGA, on-chip learning; no CORDIC involved) |

## (b) Corrections to earlier notes (`claude_toughts.md`, sections 4 and 5)

Wu 2021 (note 4.1, table 5.1 rows [1])

1. "176.6 pJ in 71.8 ns = 2.46 W" is an arithmetic slip: 176.6 pJ / 71.8 ns = 2.46 mW. The LUT version gives
   543.6 pJ / 50 ns = 10.9 mW. The remark "per-module power implausible" in table 5.1 has no basis in this number.
2. "Energy per image is not SOPs x pJ/SOP" is not an inconsistency of the paper. The arithmetic is right
   (19.6 M x 176.6 pJ = 3.46 mJ against 6.646 mJ), but the paper says that Table VI is at "synaptic module level"
   (p. 11) and does not give the scope of Table VII. The per-image value is the larger one, as expected if it includes
   more than the synapses. It can only be reported as "cannot be cross-checked".
3. "CORDIC inputs lie in about [-0.5, 0.25] (beta = 0.25, w in [0, 1])": the paper states w "ranging from -1 to 1"
   (p. 4) and gives no w_max. The interval [-0.5, 0.25] follows from w in [-1, 1] and an assumed w_max = 1; with
   w in [0, 1] it would be [-0.25, 0].
4. beta = 0.25 is stated for the simulation on p. 6; the shifter implementation with beta = 1/4, 1/8 or 1/16 is on
   p. 9 (not p. 4).
5. "exact 82.9% equals D&C's own 100-neuron number": cannot be checked from this PDF.
6. Section 1 says "w is 8 bits": in this paper the weight register is 10 bits and the trace register 8 bits (p. 8).
7. The LUT baseline uses one BRAM per synapse (Table IV), but the paper does not describe its content, so "for an
   8-bit function" is an assumption.
8. Confirmed by re-computation: Algorithm 1 as printed (no repeated iterations) has a mean absolute error floor of
   about 1e-3 (9.9E-04 at n = 16), against the reported 9.043E-05. With iterations 4 and 13 repeated the same model
   gives 3.5E-05.
9. Not in the notes: the 6-bit fast CORDIC has 2.27 average iterations in Tables I and II and 2.77 in Table VI; the
   "40.7%" energy saving is not obtained from Table VI (46.6%); Tables V and VI imply different cycle counts per SOP
   for the fast-convergence and LUT rows; speed is quoted at the maximum frequency and energy at 100 MHz.

Sheng 2024 (note 4.2, table 5.1 rows [4])

10. "Numbers copied from Wu 2021": the identity of the values is confirmed (9.043e-5; 195.4 MHz; 110 ns; 50 ns). The
    PDF gives no source, so "copied" is an inference. Two additions: the "[24]" column also does not match
    Heidarpur 2019 itself (183.4 / 212.8 MHz, Errt 0.26%, 71 mW at 40 MHz), and the values ERRT 37% and 38 mW
    occur in neither Heidarpur 2019 nor Wu 2021. The LUT "max speed" of 310.8 MHz is not in Wu 2021 either.
11. "Circular pre-rotation": the paper never uses the words circular or hyperbolic. What is printed is a block
    "Pre_rotation (rotate_into_range)" (Fig. 5), a "LUT of atan2" (Fig. 4) and a cosh/sinh sketch (Fig. 2b).
12. "Nearest-neighbour" is not the paper's term; it says "simulation steps since the last spike" (p. 4).
13. "It matches D&C's 6400-neuron number": cannot be checked from this PDF.

Bahrami and Nazari 2024 (note 4.3, table 5.1 rows [3])

14. "776 MHz with 0 registers in the exp block" mixes two blocks. The block with 0 registers is the Exp CORDIC, and
    it is reported at 769 MHz. The 776 MHz figure belongs to the Spatial-Pow-STDP block, which has 357 registers and
    1 DSP (Table 7, p. 18). The separate point is that this block is reported faster than the Pow CORDIC inside it
    (685 MHz).
15. "Single-cycle combinational exp, ln, pow": only Exp is register-free. Ln has 320 and Pow 324 registers (Table 7).
16. The Ln series error: confirmed for the printed algorithm, and the paper's Table 2 is reproduced only with the
    printed (wrong) series. But the hardware keeps the series only "up to a power of two" (p. 14), where the printed
    and the correct series are equal. So the wrong terms are not in the FPGA block as described. The "about 1000x"
    factor holds for the float algorithm at n_ln = 4 (about 900x); it is about 3700x at n_ln = 5.
17. "No numeric values": true for eta, x_tar, mu, w_max, tau_xpre, Ds, D and the time step. The PDF does give:
    w in 0 to 1, mu "a positive value less than 1", eta_IN = 0.5 eta_PY, initial weights Gaussian with standard
    deviation 0.2, 100 ms rest between patterns, and tau_m, v_thr, v_res, tau_rp, tau_L.
18. The power split (about 140 mW static, about 20 uW/MHz for the STDP block) is confirmed as a derivation from the
    two operating points of Table 8; the paper itself only says that the total includes static and dynamic power.

Heidarpur 2019 (note 4.4)

19. "All-to-all within +-20 samples": the 41-bit registers and the window are in the paper; the pairing of several
    spikes inside the window is not described, and the sampling period is not given, so +-20 samples is not shown
    to be +-20 ms.
20. The 142 LUT / 41 register difference between exp and 2^x is for the whole 20-synapse network (Table VII). The
    number of exp units in that network is not stated, so it is not a per-unit cost.
21. Not in the notes: Table III lists the simulation errors (0.003%, 0.26%) for "this work", while the FPGA values
    in Table I are larger (NRMSD 0.3951% and 2.0631%); the square has 13, 12 or 6 iterations depending on the place
    in the paper; "29% of FPGA resources" is the sum of 22% LUTs and 7% registers.

Wang 2026 (note 4.5)

22. "Software only" for MNIST is an inference. The PDF states that the FPGA network is 20-1 and does not say how
    the 784-400-400 experiment was run.
23. "Plain fixed point 8-bit about 89.3%" is read from a bar chart; the text gives only 87.46% (6 bits) and 91.30%
    (10 bits).
24. "91.5% at N = 400 is above D&C's own 87%": cannot be checked from this PDF.
25. Not in the notes: the abstract swaps the LUT and register counts (Table 1: 199 registers, 336 LUTs); 434.7 MHz
    belongs to the version without TDM while 4.6 mW, 74 ns and 199/336 belong to the TDM version; "189%" matches
    243 MHz, not 287.2 MHz; the minimum CORR in Table 2 is 99.89%, not 99.92%; A+ = 0.25 and A- = 0.5 are given.
    The columns for Heidarpur 2019 in Tables 1 and 2 contain values that are not in that paper (16-bit format,
    4.7 mW, 151.8 ns) or do not match it (error entries).

Others (note 4.6, tables 5.1 to 5.3)

26. Udeji 2022: the note says that 4 W and 7.46 W "are whole-device tool estimates dominated by I/O". The PDF labels
    them as per-neuron values (Table 3) and says separately that 92 percent "of the overall power of about 23W" was
    at the I/O ports. It does not say that 4 W and 7.46 W are whole-device figures; the three numbers do not fit
    together (8% of 23 W = 1.84 W).
27. Wu 2025: "a table in all but name" is an interpretation. The text says that the entries are computed in real
    time by the CORDIC module with adjustable sampling intervals. Support for the note exists in Fig. 6, where the
    "Weight RAM" is drawn with entries M_LTP[i][j] and M_LTD[i][j]. The size 11 x 10 is per matrix; there are two
    matrices. In section 2.2 the note says that Wu 2025 gives a programmable tau as the reason for CORDIC; the
    stated reasons are "speed, accuracy and flexibility" and a variable sampling rate (dt1, dt2), and tau is
    "usually selected to be in the form of 2^n" (p. 3).
28. Zhang 2020: "101-entry" is derived from "integers between 0 and 100" (correct). The kernel is a difference of
    two exponentials. The CORDIC it is compared with is not described at all.
29. ReLANCE: the statements about the repository cannot be checked from the PDF and were not checked here. From
    the PDF: the neuron is Hodgkin-Huxley, there is no learning hardware, the weights are called "STDP-trained"
    without description, and only an accuracy drop is given.
30. ANP-OT (table 5.2, "weight update exp/log"): the printed update formula contains exponentials of the weight,
    exp(-(w - w_min)) and exp(-(w_max - w)), multiplied by t_pre and t_post (Fig. 36.4.4). This is the
    weight-dependence role, not the timing kernel. The logarithm is named only as a capability of the operator.
    The 0.46 pJ/SOP is a whole-chip peak value at 10 MHz and 0.7 V; nothing in the digest isolates the cost of the
    CORDIC operator.
31. Table 5.2, Wu 2021 "MNIST, D&C N = 100...6400": numeric accuracies exist only for N = 100 (Table II); the other
    sizes are bars in Fig. 8.

## (c) What a survey author must know before citing these papers

1. **Not every "CORDIC" is a CORDIC rotation.**
   - Rotations with x, y, z: Wu 2021 (hyperbolic, rotation mode, conventional and angle recoding); Wang 2026
     exponential (hyperbolic form, tables not given); ReLANCE (says linear and hyperbolic modes, gives no
     equations); ANP-OT (x/y/z operator, no details); Sheng 2024 (mode not stated).
   - Shift-and-add multiplication under the name CORDIC: Heidarpur 2019 square (the linear-mode recurrence,
     written out); Wang 2026 square (table-driven signed-digit form); Udeji 2022 (plain binary expansion of the
     operands, no recurrence given).
   - Not rotations: Bahrami 2024 Exp/Ln/Pow and Heidarpur 2019 exp (products of stored exp(2^-i) constants chosen
     by input bits; Bahrami adds a polynomial tail).
   - Zhang 2020 uses CORDIC only as a comparison. Wu 2025 does not specify its CORDIC.
2. **Two different roles of the exponential.** Timing kernel exp(-dt/tau): Sheng 2024, Heidarpur 2019, Wang 2026,
   Wu 2025 (and the kernel in Zhang 2020). Weight dependence: Wu 2021 (e^(-beta w)), Bahrami 2024 ((w_max - w)^mu),
   ANP-OT (exp of the distance to w_min and w_max).
3. **Almost no accuracy number comes from hardware that contains the CORDIC.** On hardware: ANP-OT (chip) and
   Zhang 2020 (FPGA, no CORDIC). Simulation: Wu 2021, Udeji 2022. Not hardware, method not stated: Wang 2026
   (MNIST). Method not stated: Bahrami 2024 ("CORDIC based" rows), Wu 2025, ReLANCE (only a drop). No experiment:
   Sheng 2024. No dataset: Heidarpur 2019.
4. **Power is a tool estimate everywhere except ANP-OT.** Bahrami 2024 reports total device power (about 0.14 W of
   it is the zero-frequency intercept). Heidarpur 2019: XPower with a VCD at 40 MHz, one neuron. Wu 2021:
   "power simulation" at module level, tool not named. Udeji 2022: XPower, with figures that do not fit together.
   Sheng 2024, Wang 2026, Wu 2025, ReLANCE: method and scope not stated.
5. **Energy per SOP is not comparable between papers.** Wu 2021: 176.6 pJ for one synapse-module operation at
   100 MHz (simulation). Wang 2026: 225 pJ/SOP with no derivation (4.6 mW x 74 ns = 340 pJ). ANP-OT: 0.46 pJ/SOP,
   measured, whole chip, peak. ReLANCE: 26.324 mJ per inference, not consistent with its own power and latency.
6. **Headline claims that mix configurations.** Wu 2021: speed at the maximum frequency, energy at 100 MHz.
   Wang 2026: abstract mixes the TDM and non-TDM versions and swaps LUTs and registers. Bahrami 2024: the abstract's
   errors (1e-9, 1e-6, 1e-5) are for the float algorithm; the implemented blocks have 5.67e-3, 4.09e-4, 6.93e-3.
   ReLANCE: latency in ns in the table and in ms in the text. Sheng 2024: comparison column not from the cited
   paper.
7. **Second-hand numbers are unreliable.** Values attributed to Heidarpur 2019 in Sheng 2024 (Table III) and in
   Wang 2026 (Tables 1 and 2) do not match that paper. Bahrami 2024 lists Wu 2021's absolute errors at 6, 8, 16,
   24 bits under "2, 4, 8, 10 iterations" of a relative-error table. Cite each number from its own paper. The
   value 195.4 MHz occurs in three papers for three different designs: Wu 2021 (Heidarpur-type 8-bit synapse on
   Zynq), Sheng 2024 ("[24]" max speed), Wang 2026 (multiplier-based neuron on a 16-nm FPGA).
8. **Comparisons across FPGA families.** Wang 2026 compares a 16-nm device with Spartan-6 results of Heidarpur
   2019. Wu 2025 compares Spartan-7 with Spartan-6 and Altera at different frequencies. ReLANCE and Zhang 2020
   list other papers' neurons on other devices.
9. **Like-for-like baselines built by the authors exist in only a few papers, and they disagree.** Wu 2021: a BRAM
   table per synapse is faster (26.6 against 30.2 ns/SOP) and smaller in LUTs (180 against 533), but costs more
   energy (543.6 against 176.6 pJ/SOP). Zhang 2020: a logic look-up table is smaller (57 against 831 LUTs) and
   faster (2.1 against 64 ns) than CORDIC. Heidarpur 2019: replacing exp by 2^x saves 142 LUTs and 41 registers in
   the whole network; the DSP-multiplier neuron uses 6 DSPs and 73 mW against 71 mW. Wang 2026 and Udeji 2022
   compare with DSP or multiplier versions of the neuron. Bahrami 2024, Sheng 2024, Wu 2025, ReLANCE and ANP-OT
   have no implemented non-CORDIC baseline.
10. **Unit error metrics differ.** Wu 2021: mean absolute error on (-1, 1) in steps of 0.01. Bahrami 2024: mean
    relative error on random inputs (float algorithm on wide ranges; hardware on -7 to 0 and 0 to 1). Heidarpur
    2019: NRMSD. Sheng 2024: mean absolute error, range not stated. Only Zhang 2020 gives a maximum error, and
    that is for its look-up table. No paper reports the bias of the unit.
11. **Reproducibility.** Only ReLANCE gives a code URL. Bahrami 2024 offers data on request; Wang 2026 states that
    data are not shared. The angle and scale tables of the angle-recoding units (Wu 2021, Wang 2026) are not
    printed, and the printed pseudocode of Wu 2021 (Algorithm 2), Wang 2026 (Algorithms 1 and 2), Heidarpur 2019
    (Fig. 9) and Bahrami 2024 (Algorithm 2, line 21) cannot be used as printed.
12. **Short formats.** Sheng 2024, Wu 2025 and ReLANCE have 5 pages, Udeji 2022 has 6, ANP-OT is a two-page digest
    with figure pages. Details are thin for that reason.
13. **Bibliographic gaps in the PDFs.** Wu 2025 (ISCAS) and Udeji 2022 (SOCC) carry no page numbers. Wang 2026
    gives volume 54 and pages 4046-4064 but no issue number. Wu 2021 names two different Zynq devices.
