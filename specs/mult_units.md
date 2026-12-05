# Spec: squaring units for the neuron dynamics (M1 CORDIC square after Heidarpur 2019, M2, M3)

Status: draft 1, 2026-12-04. Golden model: `model/mult_units.py` (self-test: `.venv/bin/python -I model/mult_units.py`).
RTL: `rtl/gen_mult.py` → `rtl/gen_mult/`. Everything runs with `tb/run_mult.sh`. Results: `results/rtl_mult/`,
`results/neuron/`. Conventions as in `specs/exp_units.md` and `specs/rtl_units.md` (integer model = golden reference,
right shifts are floor shifts, RTL equals the model bit for bit).

Paper: Heidarpur et al., "CORDIC-SNN: On-FPGA STDP Learning With Izhikevich Neurons", IEEE TCAS-I 66(7), 2019,
pp. 2651–2661 ("the paper"; page numbers below are the journal's).

## 1. The function and the number formats

Every unit computes y = v² for a signed v.

- **Input:** integer code `vc`, two's complement, NB = 8 + F bits: −2^(F+7) ≤ vc ≤ 2^(F+7) − 1. Value v = vc/2^F,
  so −128 ≤ v < 128 (Q8.F: 8 integer bits including the sign, F fraction bits). F = 8 gives a 16-bit word, F = 16 a
  24-bit word.
- **Output:** integer code `yc`, two's complement, WO = 16 + F bits (Q16.F). Value y = yc/2^F. The same format for
  all three units, so they are interchangeable. M1 can be slightly negative; M2 and M3 never are (their sign bit is
  always 0).
- **Exact reference:** `E(vc) = floor(vc² / 2^F)`: the exact product, truncated to F fraction bits (vc² ≥ 0, so
  floor is also truncation towards zero). 0 ≤ E ≤ 2^(F+14).
- **Error of a unit:** `err(vc) = yc − E(vc)` in output LSBs (one LSB is 2^−F).
- On a bus, codes are the two's complement bit patterns: n = vc mod 2^NB, y = yc mod 2^WO.

## 2. Units

### M1 `cordic_sq(vc, f, n_frac, k=6, tie="gt")`: linear-mode CORDIC, the paper's Fig. 1 (p. 2653)

The paper's code: `y=x; z=0; for i=-k:n { if (x>0) {x=x-2^(-i); z=z+y*2^(-i)} else {x=x+2^(-i); z=z-y*2^(-i)} } return z`.
In integers, with x, y, z as codes with F fraction bits:

```
x = vc;  y = vc;  z = 0
for i = −k, −k+1, …, n_frac:             # k + n_frac + 1 iterations, always all of them
    s = 2^(F−i)                           # the code of 2^−i
    t = y·2^(−i)   if i ≤ 0               # left shift, exact
        y >> i     if i > 0               # arithmetic right shift = floor(y / 2^i)
    if x > 0:   x = x − s;  z = z + t
    else:       x = x + s;  z = z − t
return z
```

- `n_frac` is the paper's n (IzhCOR6, 8, 10, 12: n = 6, 8, 10, 12). It must satisfy 0 ≤ n_frac ≤ F, because the last
  step 2^−n must be a code. `k = 6` as in the paper; with k = 6 the unit converges on the whole bus (|v| ≤ 2^(k+1)).
- The result is z, nothing else. The iteration count does not depend on the data.
- Word lengths: x fits NB = 8 + F bits, z fits WO = 16 + F bits, t fits 14 + F bits, for every input code (tested
  exhaustively). There are no guard bits and no final rounding.

How the paper's open points are resolved:

| # | open point in the paper | resolution here | why |
|---|---|---|---|
| A1 | comparison at x = 0: Fig. 1 has `x > 0`; the caption of Fig. 11 (p. 2656) says "based on the sign of x" | `x > 0`, as the code: x = 0 takes the else branch. `tie="ge"` (sign bit: x ≥ 0 subtracts) exists only to measure the difference | the code is the only exact statement; the two choices give mirrored errors of the same size |
| A2 | iteration count: Fig. 1 `for i=-k:n` gives k + n + 1 (13 for n = 6); Fig. 11's caption says "counts from −6 to 5 … 12 iterations"; p. 2659 computes the delay as "6 ∗ 5.5 ns" | i = −k … n inclusive, k + n + 1 iterations (13, 15, 17, 19) | the code; and only this count reproduces the paper's own NRMSD of the square function (property 5). The 12-iteration reading of IzhCOR6 is this unit with n_frac = 5 |
| A3 | truncation of y·2^−i | arithmetic right shift (floor) at F fraction bits, each term separately | this is what the single shifted register of Fig. 11 does |
| A4 | internal word length (the paper: one format, 16 integer and 14 fraction bits, p. 2656) | x, y in Q8.F, z in Q16.F, no guard bits | one format for the whole datapath, as the paper; F is our parameter |
| A5 | input range: the paper sizes k for −100 ≤ v ≤ 30 | the whole bus, −128 ≤ v < 128 | k = 6 already converges there |
| A6 | output: rounding or saturation | none; z as it is | the code returns z |

### M2 `seq_sq(vc, f)`: sequential shift-and-add multiplier, two's complement, computing vc·vc

W = NB. One partial product per step, least significant multiplier bit first; the last step subtracts, because the
top bit of a two's complement multiplier has weight −2^(W−1).

```
A = vc (signed);  Q = vc mod 2^W (the multiplier, W bits);  P = 0 (signed)
for j = 0 … W−1:
    S = P                 if Q[0] = 0
        P + A             if Q[0] = 1 and j < W−1
        P − A             if Q[0] = 1 and j = W−1
    Q = (S[0] << (W−1)) | (Q >> 1);   P = S >> 1          # {P, Q} shifts right by one, arithmetic
product = P·2^W + Q        # = vc², 2W bits
return product >> F        # the upper WO bits of {P, Q}
```

P fits W bits and S fits W + 1 bits (tested exhaustively).

### M3 `comb_sq(vc, f)`: the exact product in one step

`return (vc·vc) >> F`. In hardware: `v * v` as written, signed, built by the synthesiser.

### Helpers

- `exact_sq(vc, f)`: E, the reference.
- `cordic_sq_float(x, n_frac, k=6, tie="gt")`: Fig. 1 in float64, no word length (what the paper's "computer
  simulation" most likely was; used for property 5 and for the paper-style neuron run).
- `cordic_sq_bus`, `seq_sq_bus`, `comb_sq_bus (n, c, fo, …)`: the same units on bus codes, in the calling convention
  of the exponential units (`c` is ignored), for the flow scripts.

## 3. Properties (the model's self-test checks them; F = 8 and F = 16, every input code, Python integers as oracle)

1. **M2 = M3 = E** for every code.
2. **M1 error bound:** |err| < |vc|·2^−n + n + 1 LSB for every code; in values |y − v²| < |v|·2^−n + (n+1)·2^−F.
   The first term is the algorithm (the multiplier operand is resolved to 2^−n only), the second the truncated terms
   and the final truncation of E.
3. **M1 range:** −n ≤ yc < 2^(F+15); all intermediate x, z and t fit their words.
4. **M1 is a shift-and-add multiplier with digits ±1.** The direction of iteration i is +1 exactly when bit F+1−i
   of (vc − 1 + 2^(F+7)) is 1 (for `tie="ge"`: of vc + 2^(F+7)); the only exception is the most negative code with
   `tie="gt"`. So the x register only re-derives the bits of v, and
   z = Σ ±floor(vc·2^−i).
5. **The paper's number is reproduced:** `cordic_sq_float` with n = 6 on x = −100, −99.99, …, 100 has
   NRMSD = RMS(z − x²) / (max x² − min x²) = 5.2177·10^−5, the value the paper gives for Fig. 2 (p. 2653). With 12
   iterations (n = 5) it would be 1.04·10^−4.

## 4. RTL

- Plain Verilog-2005, one file per configuration, every width from an exhaustive shadow of the model inside the
  generator. Active-low synchronous reset `rst_n`. No latches, no clock gating. Inputs are sampled into registers,
  outputs come straight from registers.
- Ports as the exponential units, so the same testbenches and flow scripts fit: `n[NB-1:0]` carries the code of v,
  `y[WO-1:0]` the result.

| unit | protocol | ports | latency (cycles) | registers |
|---|---|---|---|---|
| M1 `cordic_sq_iter_f<F>_n<n>` | iter | start, n → busy, done, y | k + n + 2 (one iteration per cycle) | x (upper 8 + n bits; the F − n low bits of x never change and are kept as one "non-zero" flag), term (14 + F, shifts right by one per cycle), step (one-hot, k + n + 1 bits, also the iteration counter), z (WO), busy, done |
| M2 `seq_sq_iter_f<F>` | iter | start, n → busy, done, y | NB + 1 (one multiplier bit per cycle) | A, Q, P (NB each), counter, busy, done |
| M3 `comb_sq_f<F>` | pipe | in_valid, n → out_valid, y | 2 (input register, combinational multiplier, output register) | n_r, v_r, out_valid, y |

- iter: `start` is accepted only when `busy` = 0; start in cycle t gives `done` = 1 for one cycle and the result in
  cycle t + latency; y is held until the next accepted start; a new start may be given in the done cycle.
- pipe: one result per cycle; y is held while `out_valid` = 0.
- **Configurations:** M1 for (F = 8; n = 6, 8) and (F = 16; n = 8, 12); M2 and M3 for F = 8 and F = 16.
- **Manifest** `rtl/gen_mult/manifest.json`: the fields of `rtl/gen2/manifest.json` that the flow reads. `role` is
  "sq", `fo` is F (the output fraction bits), `YB` = `out_width` = WO is the width of the output bus (not fo + 1),
  `c` is null, `max_err_domain` is max |err| over the whole bus. The golden model is called on bus codes as
  `model_module.model_fn(n, c, fo, **model_kwargs)` (`model.mult_units`, the `*_bus` functions) and returns the
  output bus code.
- **Vectors** `tb/vec_mult/<module>.hex`: one hex word per line, {n[NB-1:0], y[WO-1:0]}, from the model. F = 8:
  every input code. F = 16: a dense set of about 64 000 codes (bands around zero and at both ends of the range,
  powers of two and their neighbours, integers and halves, the neuron's operand stream, uniform random codes over
  the bus and over the neuron's range); the model itself is tested on every code.
- **Verification:** Icarus Verilog (OSS CAD Suite 2026-10-24), `tb/tb_iter_mult.v` and `tb/tb_pipe_mult.v`
  (copies of `tb_iter.v` and `tb_pipe.v` with separate input and output widths), bit-exact on every vector through
  the real handshake, Verilator lint, and a mutation self-test of each testbench. Report:
  `results/rtl_mult/VERIFY.md`.
- **Area probe:** not done for these units (the Yosys synthesis-only probe was dropped from this package).

## 5. The other two papers (multiplication part only; neither is built)

- **Udeji and Margala, SOCC 2022** ("Addition-based CORDIC-SNN"): the "CORDIC" is described only as writing both
  operands as sums of powers of two (their Eqs. 4–6) and using shifts and adds. There is no iteration rule, no
  word length and no iteration count. Not specified enough to build; in substance it is an ordinary shift-and-add
  multiplier, which M2 covers.
- **Wang et al., IJCTA 2026** ("adaptive pipelined CORDIC"): their Algorithm 1 works on |v|, looks up the "proper"
  step for the current residual in a table (`findProperAngle`, `findProperShift`, `findProperDirection`,
  `ListAngle`), adds or subtracts a shifted value, and stops early when the residual is below 2^−n; two pipeline
  stages (table and shift, then update and add). The table (1029 to 1421 bits, their Table 4) and the three
  functions are not given. Not specified enough to build.
