# Spec: exponential units, batch 2 (the methods of the surveyed papers)

Status: draft 4, 2026-12-05 (draft 4: an input whose output underflows makes no step; the hardware does the same).
Draft 3, 2026-12-04 (draft 1 of 2026-11-13 was a proposal; draft 2 is what is implemented; draft 3 adds the
clarifications asked for by the independent test agent, marked "clarified").
Implementation: `model/exp_units.py`. Tests: `tests/test_exp_units_batch2.py`, written by a separate agent from this
spec only. Same formats, reference, error definition and rounding rules as batch 1 (`specs/exp_units.md`, draft 3,
section 1): every unit computes y = e^(−n·c) for an integer input code n ≥ 0, the output code has Fo fraction bits
(0 ≤ y ≤ 2^Fo), the internal width is W = Fo + g with g guard bits, right shifts are floor shifts, a "rounding
shift" by s adds 2^(s−1) first (a rounding shift by 0 adds nothing), and round(v) of a constant is floor(v + 1/2).

We cannot ask the authors of the papers. Where a paper is ambiguous or incomplete, this spec states our choice; the
paper calls the unit "after [ref]". The facts about each paper, with page numbers, are in `claude_toughts.md`
section 4 and in `survey/works/*.json`.

## C2 `recode_exp(n, c, fo, guard=3, stop_bits=None, max_iters=None, const_frac=16, return_iters=False)`

Angle-recoding hyperbolic CORDIC, after Wu et al. (TCAS-I 2021, "fast CORDIC") and Wang et al. (IJCTA 2026,
"adaptive CORDIC"). A conventional CORDIC performs every micro-rotation. Angle recoding performs, at each step, only
the micro-rotation whose angle is nearest to the remaining angle, and stops when the remaining angle is small. The
number of steps therefore depends on the input.

1. **Angle and range reduction (as C1).** P = `const_frac`.
   - C = round(c·2^(W+P)); Z = rounding shift of n·C by P.
   - L = round(ln 2·2^W); q = floor(Z / L); r = Z − q·L, so 0 ≤ r < L.
2. **Constants** for the indices i = 1 … W:
   - A_i = round(atanh(2^−i)·2^W);
   - E⁺_i = round(e^(+atanh 2^−i)·2^W) and E⁻_i = round(e^(−atanh 2^−i)·2^W).
3. **Steps.** If q > Fo + 1 the output is 0 (step 4) and no step is made. Otherwise Y = 2^W and z = −r. The stop threshold is T = 2^max(W − s, 0), with s = `stop_bits` (default Fo + 1).
   At most M = `max_iters` steps are made (default W + 2). While |z| ≥ T and fewer than M steps were made:
   - a = |z|; p = bit length of a (2^(p−1) ≤ a < 2^p); b = bit p−2 of a if p ≥ 2, else 0 (the bit below the leading
     one);
   - i = W − (p − 1) − b, limited to 1 ≤ i ≤ W. This is the power of two nearest to a/2^W: 2^−i.
   - if z ≥ 0: Y = (Y·E⁺_i) >> W and z = z − A_i; otherwise: Y = (Y·E⁻_i) >> W and z = z + A_i.
4. **Output.** If q > Fo + 1 the output is 0. Otherwise y = rounding shift of Y by q + g, limited to [0, 2^Fo].
5. With `return_iters=True` the function returns the tuple (y, steps), where steps is an int64 array with the shape
   of n: the number of steps made for each input. An input with q > Fo + 1 makes 0 steps (draft 4; draft 3 counted the steps
   of such inputs, which a hardware unit has no reason to make). `stop_bits`, `max_iters` and `tail_bits` are integers ≥ 0, and only None selects a default
   (`stop_bits` = 0 gives T = 2^W; `max_iters` = 0 makes no step). The default limit W + 2 is a safety limit: the
   loop needs fewer steps.

**Relation to the papers.**
- The step of Wu's Algorithm 2 is a micro-rotation followed by a multiplication with a stored scale factor. The
  two together are exactly a multiplication by e^(±atanh 2^−i), because
  (1 ± 2^−i) = e^(±atanh 2^−i)·√(1 − 2^−2i). We merge them into one constant.
- The papers compute cosh and sinh on two datapaths and add them. With x = y the two datapaths are equal, so we keep
  one (as in C1).
- Wu's Algorithm 2 scales x and y by `ListScale[AngleIndex]` in every step, but uses the loop counter i in the
  micro-rotation (the shift 2^−i and `ListAngle[i]`) where the selected index is meant. Wang 2026's Algorithm 2 also
  updates z with `ListAngle[i]`, and its result keeps only the scale factor of the last step. We use the selected
  index in the micro-rotation and apply its factor in every step. (Corrected 2026-12-06 after the review of the paper
  draft: an earlier version of this paragraph attributed Wang's last-factor-only scaling to Wu and placed the loop
  counter in the scale correction.)
- Wu states the selection rule: "selecting the closest micro-rotation angle to the target angle" (p. 5). The
  selection circuit, the angle set and the scale table come from its ref. [21] (C. Wang, J. Luo, J. Zhou,
  Microelectronics Journal 76, 2018), which we did not consult. Wang 2026 only says "the most appropriate angle".
  We use the nearest power of two, which approximates the closest angle with a leading-one detector and one more
  bit.

## C3 `bitprod_exp(n, c, fo, guard=3, csd_terms=None, tail_bits=0, const_frac=16)`

Product of stored constants selected by the bits of the input, after Heidarpur et al. (TCAS-I 2019, from their
2016 AdEx neuron) and Bahrami and Nazari (Sci. Rep. 2024, "Exp CORDIC"). With the default arguments it is the batch-1
unit B3 unchanged.

1. **Constants.** For every input bit k = 0 … b−1 (b = bit length of the largest n of the call, at least 1):
   K_k = round(e^(−2^k·c)·2^W).
   - `csd_terms` = t (an integer ≥ 1): K_k is replaced by `spt_approx(K_k, t)`, a sum of at most t signed powers of
     two. This is a constant multiplication made of t shifted additions, as in Heidarpur et al.
   - `spt_approx(v, t)` (v an integer scalar of any sign, t an integer ≥ 1 or None; returns a Python int):
     acc = 0; repeat at most t times: r = v − acc; stop if r = 0; a = |r|;
     p = bit length of a minus 1; e = p + 1 if 2a ≥ 3·2^p, else e = p; acc = acc + sign(r)·2^e. The result is acc.
     With t = None the result is v.
2. **Products.** Y = 2^W. For k = `tail_bits` … b−1 (least significant first): if bit k of n is 1,
   Y = (Y·K_k) >> W.
3. **Tail** (`tail_bits` = tb > 0, Bahrami and Nazari): the lowest tb bits of n get no constants. Their value
   z = (n mod 2^tb)·c is applied last, as the first-order factor (1 − z):
   - P = `const_frac`; Ct = round(c·2^(W+P)); T = rounding shift of (n mod 2^tb)·Ct by P;
   - Y = Y − ((Y·T) >> W).
4. **Output.** y = rounding shift of Y by g, limited to [0, 2^Fo].

**Relation to the papers.**
- Heidarpur's pseudocode selects the constants e^(2^−i) by the binary digits of the fraction of x and multiplies
  by shift-and-add. It restricts x to [−1, 0] and does not say how a negative x is handled, how many shift-and-add
  terms a constant has, or the word length. We store the constants e^(−2^k·c) of the input bits directly, so the
  unit needs no input multiplier and no sign handling, and `csd_terms` is a parameter.
- Bahrami and Nazari use 4 constants and then a series for the remaining fraction; their hardware keeps the first
  term of the series. That is `tail_bits`.
- These units are called CORDIC in the papers. They have no rotation and no angle accumulation. They are the
  classical multiplicative normalisation with stored constants.

## B2 `shift_decay_step(Y, k, rounding)` and `shift_decay_trace(..., rounding="ceil")`

`shift_decay_step` is one time step of the batch-1 trace: Y − d, with the decrement
- d = Y >> k for "floor",
- d = (Y + 2^(k−1)) >> k for "round",
- d = (Y + 2^k − 1) >> k for "ceil" (new).

`shift_decay_trace(k, steps, fo, guard, rounding)` accepts "ceil" as well. Clarified: in `shift_decay_step`, Y ≥ 0
and k ≥ 1 are Python or numpy integer scalars of any integer type, and the result is an integer.

## Properties (the tests check these)

1. **Output range.** For every unit and setting, 0 ≤ y ≤ 2^Fo. Arrays of any shape in, int64 arrays of the same
   shape out; an empty input gives an empty output.
2. **Zero input.** `recode_exp` and `bitprod_exp` (any `csd_terms`, any `tail_bits`) give y(0) = 2^Fo exactly, and
   `recode_exp` makes 0 steps for n = 0.
3. **Batch-1 compatibility.** `bitprod_exp(n, c, fo, guard)` with the default `csd_terms` and `tail_bits` is
   unchanged (the batch-1 tests still pass).
4. **Accuracy of C2 at default settings** (guard 3, stop_bits Fo + 1): max |err| ≤ 1 output LSB for Fo = 2 … 16 and
   c in {1/40, 1/32, 1/20, 1/16, 0.25/2^4, 3/2^8, 0.25/2^8, 2^−8, 2^−12}, over n = 0 … ⌈(Fo+2)·ln 2/c⌉. On the same
   grid: steps ≤ Fo for every input, and y(n2) ≤ y(n1) + 1 for all n1 < n2.
5. **Accuracy of C3 with a tail** (c = 2^−F, Fo = F, guard 3, n = 0 … 8·2^F − 1): max |err| ≤ 1 for
   `tail_bits` ≤ F/2, for F = 8 and F = 12.
6. **`spt_approx`.** The result uses at most t signed powers of two; |v − spt_approx(v, t)| does not increase with
   t; spt_approx(v, t) = v as soon as t reaches the number of steps the greedy rule needs for v; for v ≥ 1 and
   t = 1 the result is the power of two nearest to v (a tie goes up).
7. **B2 ordering.** From the same start value, Y_ceil(t) ≤ Y_round(t) ≤ Y_floor(t) for every t, and each sequence
   is non-increasing. "ceil" reaches 0 and stays there; "floor" stops at a value below 2^k; "round" stops at a
   value below 2^(k−1).
8. **B2 "ceil" against the exact decay** (trace started at 2^W, output code = rounding shift of Y by g, compared
   with (1 − 2^−k)^t·2^Fo as a real number): with g = k the error stays in (−1.1, +0.5] output LSB for k = 4, 5, 6
   and Fo = 4, 8, 12; the raw value Y_ceil(t) never exceeds (1 − 2^−k)^t·2^W.
9. **Bit-exactness.** An independent re-implementation of sections C2, C3 and B2 from this text gives identical
   outputs (and identical step counts for C2) on several settings.
