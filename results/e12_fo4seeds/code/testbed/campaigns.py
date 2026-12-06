"""Experiment campaigns: config name -> run_dc.py arguments (campaign.py adds --seed and --out).

All campaigns use the validated float-reference settings (pilot, 2026-11-13): dt 0.5 ms, 150 ms rest, input delays,
D&C parameters, N = 100 excitatory neurons, 40 000 training examples, labels from a frozen pass over 60 000 training
examples, 10 000 test examples.
"""

BASE = ["--n", "100", "--train", "40000", "--label", "60000", "--test", "10000"]


def cost(argv):
    """Relative run time, for scheduling the longest runs first."""
    def get(flag, default):
        return float(argv[argv.index(flag) + 1]) if flag in argv else default
    n = get("--n", 100)
    return n * (get("--train", 40000) + 0.5 * get("--label", 60000) + 0.5 * get("--test", 10000))


CAMPAIGNS = {}

# E2: where is the accuracy knee? Ideal units (LUT = exact rounding) at decreasing output precision.
#  Rule P: D&C's power-law rule (their main rule); its exponential is the presynaptic trace (R1).
#  Rule E: D&C's exponential weight-dependence rule with beta = 0.25, as Wu et al. 2021 (TCAS-I) use it; it has both
#          roles: the presynaptic trace (R1) and the weight-dependence factors e^(-beta w), e^(-beta (1-w)) (R2).
e2 = {"P_float": BASE + ["--rule", "power"],
      "E_float": BASE + ["--rule", "expw", "--set", "beta=0.25"]}
for fo in (2, 3, 4, 5, 6, 8):
    e2[f"P_preLUT_fo{fo}"] = BASE + ["--rule", "power", "--pre-unit", "lut", "--pre-fo", str(fo)]
    e2[f"E_preLUT_fo{fo}"] = BASE + ["--rule", "expw", "--set", "beta=0.25", "--pre-unit", "lut", "--pre-fo", str(fo)]
for fo in (2, 3, 4, 6, 8):
    e2[f"E_wLUT_fo{fo}"] = BASE + ["--rule", "expw", "--set", "beta=0.25", "--w-unit", "lut", "--w-fo", str(fo)]
CAMPAIGNS["e2_precision"] = e2

# E3: (a) do the methods differ at the accuracy knee (trace unit, Fo = 3 and 4)? Every unit is configured to its
#     smallest setting with max |error| <= 1 LSB (model/exp_units.py, c = 1/40) or to its default.
#     (b) ablations: is an exponential needed at all? beta = 0 removes the weight dependence of rule E (Wu's two
#     CORDICs per synapse); Fo = 1 trace; a box kernel of width tau instead of the exponential trace.
CORDIC_MIN = {3: (3, 1), 4: (5, 2)}            # (iterations, guard), smallest with max |err| <= 1 at c = 1/40
BITPROD_MIN_GUARD = {3: 0, 4: 1}
e3 = {}
for rule, rargs in (("E", ["--rule", "expw", "--set", "beta=0.25"]), ("P", ["--rule", "power"])):
    for fo in (3, 4):
        pre = ["--pre-fo", str(fo)]
        it, g = CORDIC_MIN[fo]
        e3[f"{rule}_preCORDIC_fo{fo}"] = BASE + rargs + ["--pre-unit", "cordic"] + pre
        e3[f"{rule}_preCORDICmin_fo{fo}"] = BASE + rargs + ["--pre-unit", "cordic", "--unit-iters", str(it),
                                                           "--unit-guard", str(g)] + pre
        e3[f"{rule}_preBITPROD_fo{fo}"] = BASE + rargs + ["--pre-unit", "bitprod", "--unit-guard",
                                                          str(BITPROD_MIN_GUARD[fo])] + pre
        e3[f"{rule}_prePOW2_fo{fo}"] = BASE + rargs + ["--pre-unit", "pow2"] + pre
    e3[f"{rule}_preLUT_fo1"] = BASE + rargs + ["--pre-unit", "lut", "--pre-fo", "1"]
    e3[f"{rule}_preRECT"] = BASE + rargs + ["--pre-unit", "rect", "--pre-fo", "1"]
e3["E_beta0"] = BASE + ["--rule", "expw", "--set", "beta=0"]
e3["E_beta0_preLUT_fo3"] = BASE + ["--rule", "expw", "--set", "beta=0", "--pre-unit", "lut", "--pre-fo", "3"]
CAMPAIGNS["e3_methods_ablations"] = e3

# E4 (2026-11-13; decisions D10: Wu's rule is the main rule, D11: N = 400 only for final points):
#  (a) 10 seeds at the key points of E2/E3; (b) the biased-table test: is the sign of a unit's mean error what costs
#  accuracy (the smallest CORDIC is biased by about +0.23 LSB over the first 2 tau at Fo = 3)? (c) nearest-spike
#  traces (trace set to 1 at each presynaptic spike): an event-driven engine then needs only a timestamp and the
#  exp unit, no multiplier.
E = ["--rule", "expw", "--set", "beta=0.25"]
E0 = ["--rule", "expw", "--set", "beta=0"]
P = ["--rule", "power"]
CMIN4 = ["--pre-unit", "cordic", "--unit-iters", "5", "--unit-guard", "2", "--pre-fo", "4"]
CMIN3 = ["--pre-unit", "cordic", "--unit-iters", "3", "--unit-guard", "1", "--pre-fo", "3"]
SET = ["--trace-set", "1"]
e4 = {
    "E_float": BASE + E,
    "E_beta0": BASE + E0,
    "E_wLUT_fo2": BASE + E + ["--w-unit", "lut", "--w-fo", "2"],
    "E_preLUT_fo4": BASE + E + ["--pre-unit", "lut", "--pre-fo", "4"],
    "E_preCORDICmin_fo4": BASE + E + CMIN4,
    "E_preBITPROD_fo4": BASE + E + ["--pre-unit", "bitprod", "--unit-guard", "1", "--pre-fo", "4"],
    "E_beta0_preLUT_fo4": BASE + E0 + ["--pre-unit", "lut", "--pre-fo", "4"],
    "P_float": BASE + P,
    "P_preLUT_fo3": BASE + P + ["--pre-unit", "lut", "--pre-fo", "3"],
    "P_preCORDICmin_fo3": BASE + P + CMIN3,
    "P_preLUTbias+0.25_fo3": BASE + P + ["--pre-unit", "lutbias", "--unit-bias", "0.25", "--pre-fo", "3"],
    "P_preLUTbias-0.25_fo3": BASE + P + ["--pre-unit", "lutbias", "--unit-bias", "-0.25", "--pre-fo", "3"],
    "E_preLUTbias+0.25_fo3": BASE + E + ["--pre-unit", "lutbias", "--unit-bias", "0.25", "--pre-fo", "3"],
    "E_preLUTbias-0.25_fo3": BASE + E + ["--pre-unit", "lutbias", "--unit-bias", "-0.25", "--pre-fo", "3"],
    "E_set_float": BASE + E + SET,
    "E_set_preLUT_fo4": BASE + E + SET + ["--pre-unit", "lut", "--pre-fo", "4"],
    "E_set_preLUT_fo3": BASE + E + SET + ["--pre-unit", "lut", "--pre-fo", "3"],
    "E_set_preCORDICmin_fo4": BASE + E + SET + CMIN4,
}
CAMPAIGNS["e4_confirm"] = e4

# E5 (2026-11-13; D11 profiling): forward Euler explodes at N = 400 (more than about 23 simultaneous inhibitory
#  spikes give dt/tau * g_i > 2). Backward Euler (--implicit 1) is unconditionally stable. Does it change N = 100, and
#  does N = 400 then reach D&C's 87.0 % (power-law rule, 3 epochs)?
IMP = ["--implicit", "1"]
N400 = ["--n", "400", "--train", "180000", "--label", "60000", "--test", "10000"]
CAMPAIGNS["e5_integrator"] = {
    "E_float_implicit": BASE + E + IMP,
    "P_float_implicit": BASE + P + IMP,
    "E_N400_implicit": N400 + E + IMP,
    "P_N400_implicit": N400 + P + IMP,
}


# ====================================================================================================================
# E6 (2026-12-04): the campaign of the survey paper. Settings decided on 2026-12-04:
#   backward Euler for every run (stable at every N), tau_pre = 16 ms = 32 time steps (a power of two, so that the
#   shift-decay trace and the shift-based units have the same time constant as the others; the surveyed hardware
#   papers also use power-of-two time constants), N = 100, 40 000 training examples, labels from 10 000 training
#   examples (the pilot showed no difference from 60 000), 10 000 test examples.
#   Unit settings "min" = the smallest setting with max |error| <= 1 output LSB over the useful input range.
# ====================================================================================================================
import math  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
from model import exp_units as _U  # noqa: E402

C_R1 = 1.0 / 32.0
BASE6 = ["--n", "100", "--train", "40000", "--label", "10000", "--test", "10000", "--implicit", "1",
         "--set", "tau_pre=16"]
E6 = ["--rule", "expw", "--set", "beta=0.25"]
P6 = ["--rule", "power"]


def _domain(c, fo):
    return np.arange(math.ceil((fo + 2) * math.log(2) / c) + 1)


def _ok(y, n, c, fo):
    return _U.error_stats(y, _U.ref_exp(n, c, fo))["max_abs"] <= 1


def min_cordic(c, fo):
    n = _domain(c, fo)
    for m in range(1, fo + 10):
        for g in range(0, 6):
            if _ok(_U.cordic_exp(n, c, fo, guard=g, iters=m), n, c, fo):
                return f"cordic:guard={g},iters={m}"
    raise ValueError("no C1 setting")


def min_recode(c, fo):
    n = _domain(c, fo)
    for g in range(0, 7):
        for s in range(fo, fo + 4):
            if _ok(_U.recode_exp(n, c, fo, guard=g, stop_bits=s), n, c, fo):
                return f"recode:guard={g},stop_bits={s}"
    raise ValueError("no C2 setting")


def min_bitprod(c, fo, csd=None):
    """Smallest guard with max error <= 1 for full constants; the same guard is used for the few-term constants."""
    n = _domain(c, fo)
    for g in range(0, 7):
        if _ok(_U.bitprod_exp(n, c, fo, guard=g), n, c, fo):
            return f"bitprod:guard={g}" + (f",csd_terms={csd}" if csd else "")
    raise ValueError("no C3 setting")


def min_pow2(c, fo):
    n = _domain(c, fo)
    for F in range(1, fo + 4):
        for g in range(0, 6):
            if _ok(_U.pow2_exp(n, c, fo, guard=g, frac_bits=F), n, c, fo):
                return f"pow2:guard={g},frac_bits={F}"
    raise ValueError("no B4 setting")


def _pre(spec, fo):
    return ["--pre-unit", spec, "--pre-fo", str(fo)]


e6 = {"E_float": BASE6 + E6, "P_float": BASE6 + P6}
# --- block A: the trace unit (R1) with Wu's rule; weight dependence in float ---
for fo in (2, 3, 4, 6, 8):
    e6[f"E_lut_fo{fo}"] = BASE6 + E6 + _pre("lut", fo)
for fo in (3, 4, 6, 8):
    e6[f"E_c1min_fo{fo}"] = BASE6 + E6 + _pre(min_cordic(C_R1, fo), fo)
    e6[f"E_c1def_fo{fo}"] = BASE6 + E6 + _pre("cordic", fo)
    e6[f"E_c2min_fo{fo}"] = BASE6 + E6 + _pre(min_recode(C_R1, fo), fo)
    e6[f"E_c3full_fo{fo}"] = BASE6 + E6 + _pre(min_bitprod(C_R1, fo), fo)
    e6[f"E_c3t2_fo{fo}"] = BASE6 + E6 + _pre(min_bitprod(C_R1, fo, 2), fo)
    e6[f"E_b4min_fo{fo}"] = BASE6 + E6 + _pre(min_pow2(C_R1, fo), fo)
for fo in (4, 6, 8):
    e6[f"E_c3t3_fo{fo}"] = BASE6 + E6 + _pre(min_bitprod(C_R1, fo, 3), fo)
for fo in (4, 8):
    e6[f"E_b4lin_fo{fo}"] = BASE6 + E6 + _pre("pow2lin", fo)
e6["E_pow2sub_fo8"] = BASE6 + E6 + _pre("pow2sub", 8)
e6["E_pow2stair_fo8"] = BASE6 + E6 + _pre("pow2stair", 8)
e6["E_rect"] = BASE6 + E6 + _pre("rect", 1)
for fo in (3, 4):
    for bias in ("+0.25", "-0.25"):
        e6[f"E_lutbias{bias}_fo{fo}"] = BASE6 + E6 + _pre(f"lutbias:bias={float(bias)}", fo)
# the shift-decay trace (B2), k = 5 (tau about 32 steps), trace register with W fraction bits
for w in (6, 8, 10, 12):
    for rnd in ("floor", "round", "ceil"):
        e6[f"E_b2{rnd}_w{w}"] = BASE6 + E6 + ["--shift-k", "5", "--shift-rnd", rnd, "--pre-fo", str(w)]
# --- block B: the same with the power-law rule (D&C's main rule), a subset ---
for fo in (3, 4, 6):
    e6[f"P_lut_fo{fo}"] = BASE6 + P6 + _pre("lut", fo)
    e6[f"P_c1min_fo{fo}"] = BASE6 + P6 + _pre(min_cordic(C_R1, fo), fo)
    e6[f"P_c2min_fo{fo}"] = BASE6 + P6 + _pre(min_recode(C_R1, fo), fo)
    e6[f"P_c3full_fo{fo}"] = BASE6 + P6 + _pre(min_bitprod(C_R1, fo), fo)
e6["P_c1def_fo4"] = BASE6 + P6 + _pre("cordic", 4)
for fo in (4, 6):
    e6[f"P_c3t2_fo{fo}"] = BASE6 + P6 + _pre(min_bitprod(C_R1, fo, 2), fo)
for rnd in ("floor", "round", "ceil"):
    e6[f"P_b2{rnd}_w8"] = BASE6 + P6 + ["--shift-k", "5", "--shift-rnd", rnd, "--pre-fo", "8"]
for bias in ("+0.25", "-0.25"):
    e6[f"P_lutbias{bias}_fo3"] = BASE6 + P6 + _pre(f"lutbias:bias={float(bias)}", 3)
# --- block C: the weight-dependence unit (R2) of Wu's rule; trace in float (reproduces Table II of Wu et al.) ---
for fo in (2, 4, 8):
    e6[f"E_wlut_fo{fo}"] = BASE6 + E6 + ["--w-unit", "lut", "--w-fo", str(fo)]
for fo in (4, 6, 8):
    e6[f"E_wc1_fo{fo}"] = BASE6 + E6 + ["--w-unit", "cordic", "--w-fo", str(fo)]
for fo in (6, 8):
    e6[f"E_wc2_fo{fo}"] = BASE6 + E6 + ["--w-unit", "recode", "--w-fo", str(fo)]
    e6[f"E_wc3t2_fo{fo}"] = BASE6 + E6 + ["--w-unit", "bitprod:csd_terms=2", "--w-fo", str(fo)]
e6["E_wpow2sub_fo8"] = BASE6 + E6 + ["--w-unit", "pow2sub", "--w-fo", "8"]
e6["E_beta0"] = BASE6 + ["--rule", "expw", "--set", "beta=0"]
# --- block D: the hardware configuration of Wu et al. 2021: the trace is a spike counter without leak, cleared at
#     every presentation, and x_tar is the mean trace. Their learning rate is not published: three values. ---
WU = BASE6 + E6 + ["--set", "tau_pre=1e30", "--trace-clear", "1", "--xtar-mean", "1"]
for eta in ("0.005", "0.0025", "0.00125"):
    e6[f"W_count_eta{eta}"] = WU + ["--set", f"eta_post={eta}"]
    e6[f"W_count_beta0_eta{eta}"] = WU + ["--set", f"eta_post={eta}", "--set", "beta=0"]
# --- block E: combinations ---
e6["E_lut4_wlut2"] = BASE6 + E6 + _pre("lut", 4) + ["--w-unit", "lut", "--w-fo", "2"]
e6["E_lut4_beta0"] = BASE6 + ["--rule", "expw", "--set", "beta=0"] + _pre("lut", 4)
e6["E_b2ceil_w8_wlut2"] = BASE6 + E6 + ["--shift-k", "5", "--shift-rnd", "ceil", "--pre-fo", "8",
                                         "--w-unit", "lut", "--w-fo", "2"]
CAMPAIGNS["e6_paper"] = e6

# E7: N = 400 confirmation of the main points (3 epochs as D&C; labels from 10 000 examples)
BASE7 = ["--n", "400", "--train", "180000", "--label", "10000", "--test", "10000", "--implicit", "1",
         "--set", "tau_pre=16"]
e7 = {"E_float": BASE7 + E6, "P_float": BASE7 + P6,
      "E_lut_fo4": BASE7 + E6 + _pre("lut", 4),
      "E_c1min_fo4": BASE7 + E6 + _pre(min_cordic(C_R1, 4), 4),
      "E_c2min_fo4": BASE7 + E6 + _pre(min_recode(C_R1, 4), 4),
      "E_b2ceil_w8": BASE7 + E6 + ["--shift-k", "5", "--shift-rnd", "ceil", "--pre-fo", "8"],
      "E_lut4_wlut2": BASE7 + E6 + _pre("lut", 4) + ["--w-unit", "lut", "--w-fo", "2"]}
CAMPAIGNS["e7_n400"] = e7

# E8 (2026-12-04): Wu's leak-free counter trace again with larger learning rates. In E6 the accuracy still rose with
# the learning rate at 0.005, the largest value tried, so the sweep continues upward.
e8 = {}
for eta in ("0.01", "0.02", "0.04", "0.08"):
    e8[f"W_count_eta{eta}"] = WU + ["--set", f"eta_post={eta}"]
CAMPAIGNS["e8_wu"] = e8

# E9 (2026-12-05): the time constant of the trace in floating point, both rules. Tests the explanation of the bias
# effect (a unit that reads too high acts like a longer time constant) directly.
e9 = {}
for tau in ("8", "12", "14", "16", "18", "20", "24", "32"):
    b = ["--n", "100", "--train", "40000", "--label", "10000", "--test", "10000", "--implicit", "1",
         "--set", f"tau_pre={tau}"]
    e9[f"E_tau{tau}"] = b + E6
    e9[f"P_tau{tau}"] = b + P6
CAMPAIGNS["e9_tau"] = e9

# E10 (2026-12-06): the shift-decay trace at the register widths of the hardware units that were laid out
# (shiftdecay_r1_fo4_k5g5_ceil: 9 fraction bits; shiftdecay_r1_fo8_k5g5_ceil: 13), rounded up. Gives their accuracy
# and the number of decay steps on non-zero traces for the energy estimate of the paper. E_float is repeated as the
# paired reference (it must reproduce the E_float runs of E6 exactly).
e10 = {"E_float": BASE6 + E6}
for w in (9, 13):
    e10[f"E_b2ceil_w{w}"] = BASE6 + E6 + ["--shift-k", "5", "--shift-rnd", "ceil", "--pre-fo", str(w)]
CAMPAIGNS["e10_shiftw"] = e10

# E11 (2026-12-06): the weight-dependence units exactly as they were laid out (role R2 modules of rtl/gen2: the
# smallest settings of model/sizing.py; E6 had run the default settings in this role), and CORDIC or angle-recoding
# units in both roles at once. figures/check_units_tested.py verifies that the tables of these runs are bit-identical
# to the golden models of the hardware modules. E_float is repeated as the paired reference.
C1R2 = {4: "cordic:guard=2,iters=5", 8: "cordic:guard=4,iters=9"}          # cordic_iter_r2_fo4_m5g2, _fo8_m9g4
C2R2 = {4: "recode:guard=1,stop_bits=4", 8: "recode:guard=1,stop_bits=8"}  # recode_iter_r2_fo4_g1s4, _fo8_g1s8
C3R2 = {4: "bitprod:guard=0", 8: "bitprod:guard=1"}                        # bitprod_unrolled_r2_fo4_g0, _fo8_g1
e11 = {"E_float": BASE6 + E6}
for fo in (4, 8):
    e11[f"E_wc1min_fo{fo}"] = BASE6 + E6 + ["--w-unit", C1R2[fo], "--w-fo", str(fo)]
    e11[f"E_wc2min_fo{fo}"] = BASE6 + E6 + ["--w-unit", C2R2[fo], "--w-fo", str(fo)]
    e11[f"E_wc3full_fo{fo}"] = BASE6 + E6 + ["--w-unit", C3R2[fo], "--w-fo", str(fo)]
    e11[f"E_c1min{fo}_wc1min{fo}"] = (BASE6 + E6 + _pre(min_cordic(C_R1, fo), fo)
                                      + ["--w-unit", C1R2[fo], "--w-fo", str(fo)])
    e11[f"E_c2min{fo}_wc2min{fo}"] = (BASE6 + E6 + _pre(min_recode(C_R1, fo), fo)
                                      + ["--w-unit", C2R2[fo], "--w-fo", str(fo)])
e11["E_lut8_wlut8"] = BASE6 + E6 + _pre("lut", 8) + ["--w-unit", "lut", "--w-fo", "8"]
CAMPAIGNS["e11_hwunits"] = e11

# E12 (2026-12-06, after the review of version 1): 30 more seeds (10 to 39) for the floating-point reference and every
# trace unit at 4 output bits with rule (7), the precision that the paper recommends, so that the confidence intervals
# of these differences are narrow enough for the non-inferiority margin of 0.5 points. The set is fixed by this rule
# (every unit of the accuracy table at Fo = 4, plus the shift-decay trace of the 4-bit hardware unit), not by which
# rows looked borderline. The arguments are those of E6 and E10, so seeds 0 to 9 are the E6/E10 runs.
e12 = {k: e6[k] for k in ("E_float", "E_lut_fo4", "E_c1min_fo4", "E_c1def_fo4", "E_c2min_fo4", "E_c3full_fo4",
                          "E_b4min_fo4")}
e12["E_b2ceil_w9"] = e10["E_b2ceil_w9"]
CAMPAIGNS["e12_fo4seeds"] = e12
