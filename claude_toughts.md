# Claude's thoughts on the CORDIC project

My working notes for Amir and Edris: what I think the story is, what the papers really contain, my predictions, the risks,
and a log. The plan itself is in `planning.md`. Facts about the papers come from four reading agents that read all
27 PDFs in `references/` (2026-11-12). They give page numbers; I spot-checked the key claims but not every one. Items
marked *(memory)* are from my background knowledge and must be checked before they go into the paper.

## 1. The story I expect the paper to tell

1. **CORDIC is used in SNN learning for two kinds of exponentials:**
   - the STDP timing kernel exp(−Δt/τ);
   - the weight-dependence factor exp(−βw).

   Both have small inputs (Δt ≤ ~100–200 steps, so 7–8 bits; w is 8 bits) and need little output precision
   (accuracy is flat above ~6–8 bits; Wu 2021 Fig. 8 collapses only at 4 bits).
2. **For such small inputs every exact method is a function of ≤ 8 input bits,** so a 128–256-entry table is the
   natural competitor. Iterative CORDIC pays for n cycles of register clocking per evaluation. My expectation:
   - The table wins on energy at ≤ 8 bits.
   - CORDIC wins on area only at high precision (≥ 12 bits), which learning does not need.
3. **For the timing kernel there is an even simpler option:** a trace decayed by a shift every step (no exp
   at all). The fair question is then not "CORDIC vs LUT" but "exp-on-demand (event-driven) vs decay-every-step
   (clock-driven)". The crossover depends on spike activity. That is a real, useful result, and it links to Amir's
   Async_inference work (event-driven vs stepped).
4. **So the likely headline:** "for on-chip STDP at the precision learning needs, CORDIC is never on the energy
   Pareto front; a table or a shift-decayed trace is". Amir decided to include the baselines knowing this may be
   the outcome. If the data say otherwise (for example, CORDIC wins when several functions share one unit, as in
   Bahrami's exp/ln/pow, or when τ must be programmable at run time), that is the story instead.

## 2. Technical insights to build on

### 2.1 Two roles, one rule, two state forms
- With nearest-spike traces, trace(t) = exp(−(t − t_last)/τ) exactly. So:
  - the Δt-based pair rule (Sheng 2024, Heidarpur 2019, Wang 2026);
  - and the trace rule with a stored timestamp
  
  are the same learning rule.
- The implementation choice is the **state representation**:
  - **Timestamp plus exp unit on demand** (event-driven): this is where CORDIC or a table competes.
  - **Trace decayed every step** (clock-driven): no exp unit.
- All-to-all traces can also be event-driven with "lazy decay": store the trace and its last-update time, multiply by
  exp(−Δt/τ) when read. That needs an exp unit too.
- This lets one testbed cover all the timing-kernel papers.

### 2.2 Hyperbolic CORDIC for exp is multiplicative normalisation, and needs only one datapath
- With x₀ = y₀ = 1/G, the two CORDIC datapaths stay equal (x = y at every step). Then
  x_{i+1} = x_i·(1 + d_i·2^−i) and x_n = e^{z₀}.
- I checked it in float64: the two-datapath x+y and the one-datapath product agree to 1.3e-15 over z ∈ [−1.1, 1.1],
  with 12 iterations including the repeat of iteration 4.
- Consequences:
  - **The cosh + sinh structure is wasteful.** Wu 2021, Sheng 2024 and Wang 2026 all compute exp as cosh + sinh
    with two shift-add datapaths. Half of that datapath is redundant. Our C1 should use the one-datapath form,
    otherwise we compare against a strawman CORDIC.
  - **C1 and C3 belong to one family.** Heidarpur's and Bahrami's "Exp CORDIC" (products of e^(2^−i) constants
    chosen by the bits of x) is the same idea with a different constant set: binary digits of x instead of a
    signed residual with atanh(2^−i).
- **With a fixed τ the residual datapath disappears.** exp(−Δt/τ) = Π over the set bits k of Δt of e^(−2^k/τ). The
  bits of Δt choose the constants directly (B3, the UD-CORDIC idea applied to exp). That is at most 7–8
  constant-multiplications, and for a fixed τ, a 7–8-bit-input function is again just a small table. The whole
  "CORDIC" family collapses towards the LUT once τ is fixed.
- The remaining argument for CORDIC is a **programmable τ** at run time (the reason Wu 2025 gives) or **sharing
  one unit for several functions**. Both need to be in the paper as the conditions under which CORDIC could make
  sense.
- One more point on Bahrami's e^(r/Ds) distance factor: it is a constant per synapse pair. It can be precomputed
  and stored, so it needs no run-time exp at all.

### 2.3 What real neuromorphic chips do *(memory, verify)*
- Loihi: decaying traces, no exp unit.
- SpiNNaker: lookup tables for the STDP exponentials.
- ODIN and ReckOn: learning rules without exponentials.
- Industry practice already points at tables and traces. This is good context for the introduction, and it makes
  the "why CORDIC?" question legitimate rather than provocative.
- The only silicon with a CORDIC exp in STDP that I found in our set is ISSCC 2026 ANP-OT (TSMC 22 nm,
  0.46 pJ/SOP). It must be cited and positioned against: it is the strongest pro-CORDIC data point.

## 3. Predictions (to check against the data, not to steer it)

| question | prediction | why |
|---|---|---|
| accuracy vs precision | flat from ~6–8 bits; all methods equal there | Wu 2021: 8 bits = 24 bits; Bahrami: CORDIC = float within 0.05 pp |
| energy per exp evaluation at 8 bits | LUT < B3 ≈ B4 < C3 < C1 < C2 | iterative units clock registers for n cycles; C2's angle selection adds comparators |
| area at 8 bits | LUT, B4 and iterative C1/C3 within ~2× of each other | 256 × 8 bits as logic is a few hundred cells |
| area at 12+ bits | iterative CORDIC smallest | LUT grows 2^b |
| shift-decay vs exp-on-demand | shift-decay wins at high input activity, exp-on-demand at sparse activity | decay costs (#traces × #steps), exp costs (#events) |
| rectangular window (B5) | a few pp worse at N = 100 | the shape matters, but less than network size |

If the LUT does not win at 8 bits, I will look for the reason before trusting the number (flow notes 11).

## 4. Reading notes per paper (the ones relevant to STDP)

> **Corrected on 2026-12-05.** These notes are from the first reading (2026-11-12). All 21 papers were read again
> in full on 2026-12-04, with every table checked on the page images. The records in `survey/works/*.json` and the
> summaries `survey/part1_learning.md` and `survey/part2_neuron.md` are the reference and replace these notes where
> they differ. Statements of the first reading that the second reading did not support are corrected in place
> below and marked "corrected".

### 4.1 Wu et al., TCAS-I 2021, "Fast CORDIC" (the main target)
- **Role R2 only.** D&C's exponential weight-dependent rule Δw = η(x_pre·e^(−βw) − x_tar·e^(−β(w_max−w))),
  β = 0.25 (shifts), update on post spike (p.4). The pre trace is an undecayed spike counter (8 bits); removing the
  leak cost 0.7 pp at N = 100.
- **CORDIC:** two per synapse. Conventional hyperbolic as the baseline (Alg. 1). The proposed one is angle
  recoding (Alg. 2, from Wang 2018, Microelectronics J.).
  - Alg. 1 as printed has no repeated iterations. The agent's model of it floors at ~1e-3 error, while the paper
    reports 9e-5 at 16 bits, so their simulation was not Alg. 1 as printed.
  - Alg. 2: shift and angle use i instead of AngleIndex (typo); findProperAngle, the angle set and ListScale are
    not given.
- The actual CORDIC inputs are much narrower than the [−1, 1] they evaluate (corrected: the paper says w ranges
  "from −1 to 1" and gives no w_max; with w in [0, 1] and β = 0.25 the inputs lie in [−0.25, 0]).
- **Accuracy at N = 100 (Table II):**

| variant | accuracy |
|---|---|
| exact | 82.9 % (equals D&C's own 100-neuron number) |
| fast, 8 bits | 83.4 % |
| conventional, 8 bits | 83.0 % |
| fast, 6 bits | 80.8 % |
| 2^x | 73.6 % |

- **Hardware:** Zynq; the text says xc7z035, the table caption xc7z030.
  - 8-bit fast: 533 LUT/synapse; 30.2 ns/SOP; 176.6 pJ/SOP.
  - Conventional 8-bit: 244 LUT; 322.8 pJ.
  - LUT version (BRAM, 140 BRAMs): 543.6 pJ.
- **Inconsistencies:**
  - Corrected: the energy per image (6.646 mJ) cannot be cross-checked against SOPs × pJ/SOP (3.46 mJ). The
    energy per SOP is stated to be at "synaptic module level", and the scope of the per-image value is not given,
    so this is not an inconsistency.
  - Corrected: 176.6 pJ in 71.8 ns is 2.46 mW for one synapse module (the first reading wrote 2.46 W, a slip of a
    factor of 1000; there is nothing implausible in the number).
  - The paper itself has two small inconsistencies: the device (xc7z035 in the text, XC7Z030 in a caption) and the
    average iterations of the 6-bit fast CORDIC (2.27 in Tables I and II, 2.77 in Table VI).
  - The LUT baseline uses one BRAM per synapse for an 8-bit function, which is over-provisioned and explains
    "LUT costs more energy".
  - This is the paper whose "CORDIC beats LUT" claim our benchmark tests most directly.
- **Open for our spec:**
  - θ adaptation and weight normalisation are not mentioned; they probably come from BindsNET's eth_mnist.
  - η, w_max, dt and the input rate are not stated.
  - The angle set has to be designed by us (an angle-recoding hyperbolic CORDIC, documented as our design
    following their idea).

### 4.2 Sheng et al., APCCAS 2024, "Asynchronous CORDIC"
- **Rule:** pair-based Δt STDP (R1), nearest-neighbour, update on post spike.
- **Method:** "asynchronous" is the logic style (dual-rail, 4 kernels in a ring, 8 iterations instead of 12). The
  CORDIC mode is contradictory (atan2 LUT and circular pre-rotation, yet cosh/sinh). The angle sequence, repeats
  and pre-rotation are not given. A 5-bit phase sits next to 24-bit x/y.
- **The ~95 % MNIST claim is not supported by any experiment in the paper.** The only network is 784-10-10. It
  matches D&C's 6400-neuron number.
- **Numbers identical to Wu 2021's** (corrected wording; why they are identical is not known): the "conventional"
  error 9.043e-5, the Heidarpur 195.4 MHz/110 ns and the LUT 50 ns.
- No resource numbers. Power "29 mW at 50 MHz" with unknown scope.
- **Verdict:** cannot be rebuilt; describe only (C4).

### 4.3 Bahrami & Nazari, Sci Rep 2024, "spatial-pow-STDP"
- **Rule:** Δw = e^(r/Ds)·η·(x_pre − x_tar)·(w_max − w)^μ on post spikes. r is the distance on a 100×50 grid; the
  exponent is positive. No numeric values for η, x_tar, μ, w_max, τ, Ds, dt or the presentation time. The rule
  cannot be rebuilt.
- **"Exp/Ln/Pow CORDIC" are not CORDIC.** They are multiplicative normalisation with exp(2^−i) constants plus a
  short Maclaurin tail. Their algorithms reproduce their own Tables 1–3 in float64 only if:
  - `int()` is floor;
  - the Ln series uses a wrong formula (x − x²/2 − x³/6 + x⁴/24 instead of x − x²/2 + x³/3 − x⁴/4).

  On the (0, 1) range their rule uses, the printed series costs about 1000× accuracy. Corrected: this concerns the
  printed algorithm only. The hardware keeps the series "up to a power of two", where the printed and the correct
  series are equal, so the wrong terms are not in the FPGA block as described.
- **Hardware:**
  - Only the learning block was built: single-cycle combinational exp (370 LUT), ln (2393), pow (2876).
  - Corrected: the first reading mixed two blocks. The block without registers is the Exp unit (769 MHz). The
    776 MHz belongs to the learning block, which has 357 registers and 1 DSP. What remains odd is that the learning
    block is reported faster than the Pow unit inside it (685 MHz), and how a maximum frequency was obtained for a
    block without registers is not described.
  - The power is ~140 mW device static plus ~20 µW/MHz dynamic (≈ 20 pJ per cycle for the STDP block, estimate).
- **93 % on CIFAR-10** from 8×8 average-pooled inputs with an unsupervised network has no explanation in the
  paper. Unverified.
- **Use for us:** their exp, ln and pow units at unit level (C3 family, bug fixed, both versions reported). Not
  the rule, and not the accuracies.

### 4.4 Heidarpur et al., TCAS-I 2019, "CORDIC-SNN"
- **Rule:** pair-based Δt, additive, τ± = 20 ms, A+ = 2, A− = 4, w clamped. Spike history in 41-bit shift
  registers (all-to-all within ±20 samples).
- **Exp:** C3 (product of e^(2^−i) constants, from their 2016 AdEx paper), input restricted to [−1, 0]. The
  pseudocode has an indexing bug and computes e^(+x). How negative inputs are handled, 6 or 8 iterations, the word
  length and the constant approximations are not stated.
- **No dataset;** 20-1 network, bimodal weights only.
- **Data point:** the network with the exp unit has 142 LUTs and 41 registers more than the one with the "2^x by
  shift" unit (Table VII). Corrected: this is the difference for the whole 20-synapse network, and the number of
  exp units in it is not stated, so it is not the cost of one unit.

### 4.5 Wang et al., IJCTA 2026, "Adaptive pipelined CORDIC"
- **Extends Heidarpur.** Angle recoding with early stop, two-stage pipeline; Δt-indexed tables with τ folded in.
  Nearest-neighbour Δt rule, τ = 20 ms, w ∈ [0, 10].
- The pseudocode has three bugs, and ListAngle and ListScale are not given. It cannot be rebuilt as published.
- **MNIST (D&C, N = 400, 10k training images; not on the FPGA, which holds the 20-1 network; the simulator is not
  stated):** float 91.51 %, adaptive 8-bit 90.02 %,
  traditional 8-bit 87.11 %, plain fixed point 8-bit ≈ 89.3 %.
  - Adaptive CORDIC beating exact fixed point at the same width is implausible.
  - 91.5 % at N = 400 is above D&C's own 87 %.
- **Use for us:** the idea feeds C2 (our own angle-recoding design); the numbers do not.

### 4.6 Others
- **Wu et al., ISCAS 2025 (pair/triplet):** the CORDIC is incidental and unspecified. The exp matrix has at most
  11×10 entries, so it is a table in all but name. Useful as an argument.
- **Zhang et al., Neurocomputing 2020:** a 101-entry LUT (57 LUTs, 1 cycle) replaced CORDIC (831 LUTs, 16 cycles)
  for a fixed exp kernel. Published support for our expectation.
- **Udeji & Margala, SOCC 2022:** no STDP; the "CORDIC" is an ordinary shift-and-add multiplier; the 4 W / 7.46 W
  figures are tool estimates that the paper labels per neuron. Corrected: the paper does not say they are
  whole-device values; it says separately that 92 % of "about 23 W" overall went to the I/O ports, and the three
  numbers do not fit together (8 % of 23 W is 1.84 W). Not usable as data.
- **ReLANCE (TVLSI 2026):** the neuron is HH. The repository's "cordic" functions are exact arithmetic and float
  np.exp, with no STDP. Out of scope.
- **The four general CORDIC papers** (Volder, CORDIC II, UD CORDIC, Hybrid CORDIC) are all circular-mode only.
  Hyperbolic exp rests on Walther 1971, which we do not have locally yet; I would add it. UD CORDIC's
  bit-controlled constant product is the idea behind B3.

## 5. Tables

### 5.1 Corrections to Edris's comparison table (CORDIC_SNN_Comparison_Tables.pdf)

| ref | Edris's entry | correction |
|---|---|---|
| [1] Wu 2021 | CORDIC "computes STDP terms" | it computes the weight-dependence factors e^(−βw), e^(−β(w_max−w)); traces have no decay |
| [1] | xc7z035fbg676-2 | the text says xc7z035, the Table IV caption xc7z030; cite both or neither |
| [1] | 6.646 mJ/image, 176.6 pJ/SOP | corrected: the two have different or unstated scopes and cannot be cross-checked; the per-module power is 2.46 mW |
| [2] Udeji 2022 | ≈4 W vs 7.46 W per neuron | corrected: tool estimates labelled per neuron; they do not fit the paper's own "92 % of about 23 W at the I/O ports"; not usable |
| [3] Bahrami 2024 | "Exp, Ln, Pow CORDIC" | not CORDIC (multiplicative normalisation + Maclaurin); Ln series bug |
| [3] | 776 MHz | corrected: this is the learning block (357 registers); it is reported faster than the Pow unit inside it (685 MHz); the Exp unit (769 MHz) has no registers |
| [3] | 0.155 W at 776 MHz | ~140 mW of it is device static power |
| [4] Sheng 2024 | ~95 % MNIST | no experiment in the paper supports it; the network is 784-10-10 |
| [4] | comparison numbers | several are identical to Wu 2021's values; the column labelled as Heidarpur 2019 does not match that paper |
| [5] ReLANCE | open-source code | incomplete: no CORDIC in the Python model, no STDP, fixed weights |
| missing | | Heidarpur 2019 (CORDIC-SNN, STDP), Wang 2026 (adaptive CORDIC, STDP, MNIST), Wu 2025 (pair/triplet, MNIST), ANP-OT ISSCC 2026 (silicon) |

### 5.2 The STDP-relevant papers in one view

| paper | exp role | CORDIC family | rebuildable? | dataset |
|---|---|---|---|---|
| Wu 2021 TCAS-I | R2 weight dependence | C1, C2 | C1 yes; C2 as our own design | MNIST, D&C N = 100…6400 |
| Sheng 2024 APCCAS | R1 timing | C4 (async) | no | claims MNIST, no experiment |
| Bahrami 2024 Sci Rep | R2 pow, distance factor | C3 + Maclaurin | units yes (bug fixed); rule no | MNIST/EMNIST/CIFAR (unverified) |
| Heidarpur 2019 TCAS-I | R1 timing | C3 | mostly, with stated assumptions | none |
| Wang 2026 IJCTA | R1 timing | C2 | idea only | MNIST, D&C N = 400 (software) |
| Wu 2025 ISCAS | R1 timing (matrix) | unspecified | no (but it is a LUT in practice) | MNIST |
| ANP-OT ISSCC 2026 | weight update exp/log | fused CORDIC sub-operators | no (silicon, few details) | gas/VOC, clinical breath |

### 5.3 The other papers in the collection (for related work)

> **Corrected on 2026-12-05:** this table is from the first, quick classification. The second reading
> (`survey/part2_neuron.md`) corrects it: Hao 2021 computes exp, cosh and division (no tanh); Seyedbarhagh 2023
> uses linear CORDIC for multiplication and division only; Khoyratee 2019 computes tanh and cosh of refitted gating
> functions (no exp); Chen 2026 and Haghiri 2026 use vendor CORDIC IP cores on fitted substitutes of the model
> terms; Abdel-Hafez 2024 describes no CORDIC algorithm; Nazari 2024 names no device; ANP-OT's exponentials are
> functions of the weight (weight dependence), not of spike times.

| paper | CORDIC used for | learning | dataset | platform |
|---|---|---|---|---|
| Hao 2021 Neurocomputing (respiratory CPG) | exp, cosh, tanh, division | no | no | Stratix III |
| Seyedbarhagh 2023 T-MRB (neuro-glial) | mult/div, nonlinear functions | no | no | Virtex-7 |
| Yang 2019 NER (retina) | hyperbolic/exp | no | no (camera) | Cyclone IV |
| Abdel-Hafez 2024 Access (memristive Wilson) | cosh (hybrid with piecewise linear) | no | no | Virtex-5 |
| Chen 2026 TCAS-II (Rulkov) | exponential binary power | no | no | Virtex-4 |
| Bonabi 2014 Front. Neurosci. (HH network) | exp fraction + LUT integer part | no | no | Virtex-7 |
| Khoyratee 2019 Front. Neurosci. (HH) | exp, tanh | no | no | Kintex-7 |
| Hao 2019 Front. Neurosci. (Purkinje) | exp with 2^A·e^(b·ln2) range extension, division | no | no | Stratix III |
| Zakaleh 2026 ESL (FitzHugh-Nagumo) | sinh for the cubic term | no | no | Zynq 7100 |
| Haghiri 2026 TIM (Hindmarsh-Rose) | sin/cos | no | no | Spartan-3, Virtex-5 |
| Nazari 2024 Sci Rep (Hindmarsh-Rose) | x², x³ (linear mode) | no | image processing, no training | Xilinx |
| ReLANCE 2026 TVLSI (HH) | exp, mult, div | "STDP-trained", not on chip | MNIST (drop only) | VC707 |

## 6. Risks and how I would handle them

- **"Your implementation of method X is not theirs."**
  - Specs that list every assumption.
  - Reproduce their published error figures where possible.
  - Where a paper's method is under-specified, call our version "after [ref]" and say so.
- **A strawman CORDIC.** Use the best CORDIC we can build: the one-datapath form (2.2), the best iteration count
  for the precision, and both iterative and unrolled forms. A reviewer must not be able to say we compared a good
  LUT with a bad CORDIC. Likewise, the LUT must be a proper logic ROM, not one BRAM per synapse as in Wu 2021.
- **Tone.** Several papers have unsupported or copied numbers. A benchmark paper is not a takedown:
  - mention only what affects the comparison;
  - use neutral wording;
  - no contact with the authors (decided 2026-11-12), so we report what the papers say, not what we suspect.
- **The outcome.** The project started from an interest in CORDIC, and the benchmark may end with "CORDIC is not
  needed". Both of us know that from the start; the paper is useful either way.
- **Accuracy noise.** D&C accuracy varies by ±1 pp between seeds at N = 100. That is why we use 10 seeds and
  iso-accuracy points instead of single runs.
- **Page budget.** 4.5 pages means one method table, one accuracy-vs-precision figure, one energy/area Pareto
  figure and one activity-crossover figure at most. Everything else goes into a supplementary document or the
  repository.
- **Weak link to Amir's priority of open, reproducible flows.** It is fine: LibreLane and sky130 are open, and the
  models and RTL can be released.

## 7. Things I am unsure of

- **The exact D&C learning rule for rule T.** D&C's code uses the triplet-like "post2-before" term; BindsNET's
  eth_mnist uses PostPre with weight normalisation. To be fixed in the testbed spec. The choice does not change the
  comparison, because every exp method sees the same rule.
- **Whether the 1 ms step and state reset** (instead of 0.5 ms and a 150 ms rest) change accuracy noticeably.
  The P2 pilot will tell.
- **Memory energy at Level 2.** If state memory dominates, the exp-method differences shrink at system level. That
  is a valid result, but it changes the headline from "LUT beats CORDIC" to "the exp method does not matter,
  pick the cheapest". Worth knowing early: I would do a quick estimate in P1 from the cell counts.
- **GPU time for N = 400 with 10 seeds and all methods.** Measure in the pilot before promising.

## 8. Log

- **2026-11-09:**
  - Read the e-mail thread and Edris's tables.
  - Cloned the Overleaf to `paper/`; it contains only the IEEEtran how-to template.
  - Checked the ReLANCE repository (incomplete).
  - Recommended the benchmark approach.
- **2026-11-12:**
  - Amir decided: benchmark on one shared testbed; STDP on chip; LUT and shift-decay baselines; sky130; MNIST
    (to confirm).
  - Four agents read all 27 PDFs in `references/` (reports summarised in section 4).
  - Checked the one-datapath CORDIC identity in float64.
  - Wrote `planning.md` and this file.
  - Nothing pushed to Overleaf, nothing sent to Edris.
- **2026-11-12 (later):**
  - Amir answered D1–D9: all recommendations accepted (D2 and D5 to be checked again later); we do not contact the
    authors; Edris follows the work through the shared Google Drive folder `CORDIC`.
  - Both files updated with the decisions and rewritten for Amir and Edris as readers; uploaded to Drive.
- **2026-11-13 (night):** Amir asked to start experiments. Everything is in `results/README.md`; in short:
  - **Testbed:** the float Diehl & Cook reference is validated at N = 100.
    - Wu 2021's rule (exponential weight dependence, β = 0.25): 83.3 %.
    - D&C's power-law rule with the public code's parameters: 78.0 %. D&C retuned two parameters for N = 100
      without publishing them.
    - A 1 ms step makes forward Euler unstable, so the testbed keeps 0.5 ms.
    - The simulator is CPU numba: 3.3 min per run, so the GPU is not needed.
    - N = 400 was about 15× slower than estimated and was stopped; to be profiled.
  - **Units:** batch 1 is implemented bit-exactly. A separate test agent wrote 305 tests from the spec alone, found
    one spec error (the shift-decay bound) and several ambiguities, now resolved in draft 3. Unit sizing for 1 LSB
    is in `results/units/SIZING.md`.
  - **E2 (precision knee):** the trace needs about 4 bits. Wu's weight-dependence factor works at 2 bits.
  - **E3 (methods at the knee and ablations):**
    - β = 0 (no weight-dependence exponential at all) costs at most about 1 pp, which is n.s. with 3 seeds. Wu's
      two CORDICs per synapse may be unnecessary.
    - A box kernel loses 12–32 pp, so the trace does need an exponential, but a coarse one.
    - The cheapest CORDIC that meets max |err| ≤ 1 loses 3–6 pp on the power-law rule. Its error is biased upward
      (+0.23 LSB over the first 2τ at 3 bits), so the accumulating trace decays too slowly.
    - Lesson: a unit-level error bound is not enough; compare at network-level iso-accuracy (as planned), and
      report the bias.
  - **RTL:** batch 1 (96 modules) is bit-exact against the models. The Yosys area probe has the LUT smallest at
    every precision in both roles, so my prediction "CORDIC is smallest at 12+ bits" does not hold for these short
    input ranges.
  - **Flow note:** I reported a Yosys/ABC hang with a long TMPDIR to `flow_notes/inbox/`.
  - **Repository:** the private GitHub repository was created (D6).
  - **Mistake on my side:** I edited `testbed/dc_sim.py` while the pilot was forking workers from it. I noticed it
    and reverted within a minute; no run was affected (verified: no worker started in that window). Since then every
    campaign runs from a frozen copy of the code (`testbed/campaign.py prepare`).
- **2026-11-13 (day):**
  - Amir agreed with D10 (Wu's rule as the main rule) and D11 (N = 400 only for final points, after profiling).
  - **E4 (10 seeds, paired):**
    - the bias hypothesis is confirmed (+0.25 LSB: −3 to −7 pp; −0.25 LSB: +1.2 to +2.5 pp);
    - a 4-bit trace and a 2-bit weight dependence equal float;
    - β = 0 costs 1.3 pp;
    - nearest-spike traces cost 5 pp, so accumulating traces and a multiplier are needed.
  - **N = 400 profiling (E5):** forward Euler explodes; backward Euler is stable. Wu's rule reaches 85.4 % and the
    power-law rule 82.6 % at N = 400. Backward Euler moves N = 100 by up to −2.5 pp, so one integrator is needed
    for all final numbers.
  - Wrote proposals: `specs/engine.md` (D5) and `specs/exp_units_batch2.md` (D2).
  - **Repository made public at Amir's request:**
    - the history was rewritten to remove `drive_ids.json` (the Drive folder is link-editable);
    - author email changed to the GitHub noreply address and the Claude trailers removed (Amir's choices);
    - a recovery bundle of the old history is in the session scratchpad.
    - GitHub may keep the unreachable old commits until its garbage collection; their SHAs were never public.
- **2026-11-13 (later):** Amir dropped Google Drive: "delete everything, we will continue with GitHub".
  - The Drive mirror and its local id file are gone; Edris follows the public repository.
  - Trashing the Drive folder `CORDIC` failed because the claude.ai Drive connector timed out and reported
    "credential validation failed". Amir can delete the folder himself, or I trash it once the connector works.
- **2026-11-14:** the Drive connector worked again. The folder `CORDIC` still held only my three uploads (Edris had
  added nothing), and I moved it to the trash, as Amir asked on 2026-11-13. Permanent deletion happens when he
  empties the Drive trash.
- **2026-12-04:** Amir delegated the open decisions and asked for a survey paper with a reproduced comparison:
  first version fast, then a review by an agent, then a second version. The decisions I took are in `planning.md`
  (table C1–C10). Work started the same day:
  - **Agents in parallel:** two readers extract the survey table from the 21 papers (`survey/works/`); one searches
    the databases for further works and builds a verified bibliography; one builds the sky130 measurement flow
    (`flow/`); one re-implements Heidarpur's CORDIC square with the Izhikevich neuron; one writes the RTL of the
    batch-2 units; one writes independent tests for them.
  - **Batch-2 units** are in `model/exp_units.py`. The angle-recoding CORDIC with its scale correction is a product
    of the constants e^(±atanh 2^-i); so C2 and C3 are the same kind of unit with different constant sets.
  - **Wu's Table I** (average iterations of the fast CORDIC): our greedy recoding needs 2.3 / 2.9 / 5.6 / 8.1 steps
    at 6 / 8 / 16 / 24 bits with the nearest-angle rule and 2.9 / 3.9 / 7.9 / 12.0 without overshoot; Wu reports
    2.27 / 4.18 / 7.88 / 10.48. (Corrected 2026-12-06: the paper does state the rule, the closest micro-rotation
    angle, p. 5; its selection circuit is in its ref. [21], which we did not consult. The closest-angle rule matches
    at 6 bits only.)
  - **Campaign E6** (96 configurations, final settings) is running.
  - The session scratchpad was cleared by the system since November, so the recovery bundle of the old git history
    (before the public rewrite) no longer exists.
- **2026-12-05:** second API-limit interruption on 2026-12-04 (four agents stopped; their files are saved).
  - The two reading agents finished all 21 records. Their re-reading showed that several statements of my first
    notes about named papers were wrong or too strong (a factor-1000 slip in a power figure, two blocks of one
    paper mixed up, an "inconsistency" that is none, a claim the paper does not make). I corrected them in place in
    sections 4 and 5 of this file, which is public.
  - Campaign E6 is complete with 10 seeds, E7 (N = 400) and E8 too.
  - From now on at most two agents run at a time, and I write the survey section myself.
- **2026-12-06:** the hardware measurement is done and the first full draft of the paper exists (local, not on
  Overleaf).
  - **Flow:** the flow agent's pipeline (`flow/`) hardens every unit with one configuration, verifies the routed
    netlist against the model and measures the energy per operation; I accepted its settings for all units
    (`planning.md` C11). One lane was blocked by a unit whose routing does not converge at 50 % utilisation
    (`pow2_r1_fo12_f11g0`); I cancelled that lane and ran its other units separately.
  - **What the layouts say** (`results/hw/PAPER_TABLE.md`): for the 8-bit inputs of the learning rule the two
    cheapest exponential units are the table (synthesized into logic, not a memory) and the unrolled product of
    stored constants: the table at 8 and 12 output bits, the product of constants at 4 bits. Iterative units are
    not smaller than unrolled ones below 12 bits and spend about a third of their energy in the clock network;
    angle recoding saves energy against the iterative CORDIC but needs a multiplier.
  - **A like-for-like correction:** the first table units had only an output register, the unrolled units an
    input and an output register. At these sizes the 9 extra flip-flops decide the order, so I added tables with an
    input register (`rtl/gen2r`, tag `v1r`); these are the "Table" rows of the paper. With equal registers the
    4-bit table is no longer the smallest unit (the unrolled product of constants is 15 % smaller).
  - **A surprise:** the table of the general exponential with 11 input bits (2048 entries) is still smaller than
    every CORDIC, with about 500 cells, because the function is smooth and logic minimization compresses it. So I also hardened
    the 15-bit table (`planning.md` C12): after synthesis it has 3468 cells, three times the area of the iterative
    CORDIC of that size. The crossover between table and CORDIC lies between 11 and 15 input bits for this function.
  - **Advisor review before writing** (a second model that reads the whole session) found three things that I
    fixed: (1) the weight-dependence units of the accuracy campaign had default settings while the laid-out units
    have the smallest settings, so campaign E11 repeats them with identical units, and
    `figures/check_units_tested.py` now checks bit-identity for every laid-out unit of up to 8 bits; (2) the
    shift-decay counts must come from the register widths that were laid out (campaign E10); (3) two sentences
    about Loihi and SpiNNaker were not backed by a source that I had read, so one was removed and the other reduced
    to what Michaelis et al. 2022 state.
  - **Energy of learning** is an estimate (`results/hw/SYSTEM.md`): event counts times unit energies. An
    event-driven trace with a table and a multiplier needs several times less arithmetic energy than a clock-driven
    shift-decay trace with gated clocks; with an iterative CORDIC the advantage almost disappears (corrected after the
    review: under other register sizings and clock accountings the ratio is 0.46 to 2.1, so neither design is
    clearly cheaper with an iterative CORDIC). The units are
    idle in more than 99 % of the clock cycles, so without clock gating the clock network dominates everything.
  - **The CORDIC square** (`results/hw/m1/`): larger than an exact sequential multiplier in every case and more
    energy in three of four cases (not for n = 8 in the 24-bit word, where the CORDIC square needs 16 cycles and
    the exact multiplier 25).
  - Next: review of version 1 by an independent agent, then version 2.
- **2026-12-06 (night, later):** version 1 of the draft is frozen in a local review folder and an independent
  reviewer agent is reading it. Meanwhile:
  - **FPGA resources** of every unit (Vivado, Spartan-7 part, the fabric of the 7-series devices most surveyed works
    use). The first batch ran all units in one Vivado session and gave some netlists with registers or logic
    missing, silently; with one fresh process per unit the counts are consistent, and every netlist now passes a
    simulation against the unit's own vectors before its numbers are used. Reported to the flow notes inbox.
  - **Squaring units with shuffled operands:** the single-cycle multiplier needs 31 % more energy when the neuron's
    membrane potentials arrive in random order; the iterative units do not change. The CORDIC square still needs
    about 5 times the energy of the single-cycle multiplier.
- **2026-12-06 (morning): review of version 1 and work on version 2.**
  - The reviewer agent's verdict: major revision, with 13 major and 29 minor issues. The most serious: statements
    about named works that the records contradict (above all the two angle-recoding papers: Wu 2021 does state its
    selection rule, the closest angle; the loop counter is in their rotation step, not in the scale correction), a
    survey count that mixed versions of the same work, statistics that could not support "4 bits suffice", and
    hardware comparisons whose margins were inside the flow overhead.
  - I checked the angle-recoding statements on the PDFs myself (Wu p. 5, Wang p. 6) before changing anything, and
    corrected the paper, `specs/exp_units_batch2.md` and this file.
  - Extra runs for version 2: the close-call units at 45 and 35 % utilization (the area changes by at most 2.7 %, the
    energy by at most 4.8 %, no ranking changes); base-2 units for the wide input (a range-reduced table; the
    iterative CORDIC is still the smallest at 15 input bits); a 10-bit shift-decay unit for a fairer clock-driven
    estimate; 30 more seeds for the 4-bit trace units (E12); the weight-dependence units exactly as laid out (E11).
  - Pairing by seed brings no correlation between a unit and the reference (median about 0), so the paired test is
    effectively unpaired; a loss of about 1.5 points is the smallest that 10 seeds detect with the Bonferroni
    correction of the accuracy table. The margin of 0.5 points, set in November, is now tested with a one-sided bound
    on 40 seeds.
  - **What the 40 seeds at 4 bits found (E12):** the two conventional CORDICs (smallest and default setting) and Base2,
    the 3 units with a bias of about +0.1 LSB, lose about 0.5 points (p = 0.002, 0.004, 0.008); the table, Recode,
    Const and Shift show no significant loss (the table's one-sided bound is -0.49, just inside the 0.5 margin). So the
    bias effect is visible at the recommended precision too, and "4 bits suffice" holds only for units without a
    positive mean error.
  - The two units that never finished routing (the 15-bit table, the 12-bit Base2 of role R1) were cancelled after
    about 5 hours; the paper uses their post-synthesis areas (`results/hw/extra/`).
- **2026-12-06 (afternoon): version 2 on Overleaf.** Amir approved the push. The Overleaf project held only the
  class file, so the 9 local commits went up as a fast-forward, and nothing on Overleaf was replaced. Before the push,
  the committed tree was compiled alone in an empty folder: 17 pages, no undefined references, and the same text as
  the version 2 PDF built before the push. Version 2 has not had a second review. From now on Overleaf is the
  shared copy:
  - `paper/` is pulled before every edit, and every later push needs Amir's OK again.
  - Text is edited in `main.tex` and `sections/`. The files `numbers*.tex`, `tables/` and `figs/` are written by the
    scripts in `figures/`, and each new run of these scripts overwrites them. `build_paper.sh` rewrites `refs.bib`
    from `survey/refs.bib` at every build. A hand edit in these files is lost, so new references go to
    `survey/refs.bib`.
  - Still open for Amir: the venue (17 pages), "Like-for-Like" in the title, the AI acknowledgment, the author
    order and Edris's affiliation, a release tag at submission, the shift-and-add Recode and FPGA power.
