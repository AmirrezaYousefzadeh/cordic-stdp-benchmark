"""Golden outputs of a unit, computed with the project's bit-accurate models from its manifest entry.

Which model: the entry's own fields when it has them (the final manifests: `model_module`, `model_fn`, `model_kwargs`,
called as fn(n, c, fo, **model_kwargs)); otherwise, for the first manifest (rtl/gen), the table GOLDEN below with the
keys of `params` that are arguments of the function, as rtl/gen_units.py calls the model. An entry without either
stops with an error.

The exhaustive vector file of the unit (written by the RTL generator from the model when the RTL was generated) is a
second source: check_against_vectors() requires the model of today to give every vector of the file, and, for units
with a data-dependent latency, every step count of the step file. A difference means the model changed after the RTL
was generated.

Output width: `YB` bits when the entry states it (the trace multiplier's output is wider than Fo + 1), else Fo + 1.
Units with a data-dependent latency (`variable_latency`): latency = latency_overhead + steps, where steps is the
model's step count (return_iters=True), and 0 for the inputs whose output underflows (n >= n_underflow: the unit
makes no step), as the entry's `latency_rule` says.
"""
import hashlib
import importlib
import inspect
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from model import exp_units as M  # noqa: E402

MODEL_FILE = os.path.join(ROOT, "model", "exp_units.py")

# first manifest only: unit kind -> (model function, fixed keyword arguments)
GOLDEN = {
    "lut": (M.lut_exp, {}),
    "cordic_iter": (M.cordic_exp, {}),
    "cordic_unrolled": (M.cordic_exp, {}),
    "bitprod_iter": (M.bitprod_exp, {}),
    "bitprod_unrolled": (M.bitprod_exp, {}),
    "pow2": (M.pow2_exp, {"mode": "table"}),
}


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def model_sha256():
    return sha256_file(MODEL_FILE)


def load_entry(manifest, name):
    man = json.load(open(manifest))
    ents = [e for e in man["modules"] if e["name"] == name]
    if len(ents) != 1:
        raise SystemExit("%d entries named %s in %s" % (len(ents), name, manifest))
    return ents[0], man


def ybits(ent):
    return int(ent.get("YB") or ent["fo"] + 1)


def model_call(ent):
    """(function, keyword arguments) of the model call that gives y(n) for this unit."""
    if ent.get("model_fn"):
        mod = importlib.import_module(ent.get("model_module") or "model.exp_units")
        return getattr(mod, ent["model_fn"]), dict(ent.get("model_kwargs") or {})
    if ent["unit"] not in GOLDEN:
        raise SystemExit("golden.py: module %s has no model_fn and its unit kind '%s' is not in GOLDEN"
                         % (ent["name"], ent["unit"]))
    fn, fixed = GOLDEN[ent["unit"]]
    names = inspect.signature(fn).parameters
    kw = {k: v for k, v in ent.get("params", {}).items() if k in names}
    kw.update(fixed)
    return fn, kw


def y_of_n(ent, n):
    """Output codes y for the input codes n (pipe and iter units): an int64 array of the same shape."""
    fn, kw = model_call(ent)
    n = np.asarray(n, dtype=np.int64)
    return np.asarray(fn(n, ent["c"], ent["fo"], **kw), dtype=np.int64)


def latency_of_n(ent, n):
    """Latency in cycles of every operation (iter units): the entry's fixed latency, or, for a unit with a
    data-dependent latency, latency_overhead + steps (0 steps where the output underflows). 0: unknown."""
    n = np.asarray(n, dtype=np.int64)
    if ent.get("variable_latency"):
        fn, kw = model_call(ent)
        _, steps = fn(n, ent["c"], ent["fo"], return_iters=True, **kw)
        steps = np.asarray(steps, dtype=np.int64)
        if ent.get("n_underflow") is not None:           # absent: no input code of the bus underflows
            steps = np.where(n >= int(ent["n_underflow"]), 0, steps)
        return steps + int(ent["latency_overhead"])
    lat = ent.get("latency")
    lat = lat if isinstance(lat, int) and not isinstance(lat, bool) and 0 < lat < 256 else 0
    return np.full(n.shape, lat, dtype=np.int64)


def call_text(ent):
    if ent["protocol"] == "trace":
        p = ent["params"]
        return "shift_decay_step(Y, k=%d, rounding='%s'), output (Y + 2^(g-1)) >> g with g=%d" % (
            p["k"], p["rounding"], p["guard"])
    fn, kw = model_call(ent)
    return "%s.%s(n, c=%r, fo=%d%s)" % (fn.__module__, fn.__name__, ent["c"], ent["fo"],
                                        "".join(", %s=%r" % kv for kv in sorted(kw.items())))


# ---- trace units (shift-decay): one update of the stored trace per cycle

def trace_step(ent, y_old, set_, decay):
    """(y_new, y_out) of one trace update: y_new = set ? 2^W : decay ? one model step : y_old; y_out is the output
    code of y_old (the model's rounding shift by the guard bits, limited to 2^Fo)."""
    p = ent["params"]
    W, g, fo = ent["W"], p["guard"], ent["fo"]
    y_old = int(y_old)
    if set_:
        y_new = 1 << W
    elif decay:
        y_new = int(M.shift_decay_step(y_old, p["k"], p["rounding"]))
    else:
        y_new = y_old
    y_out = (y_old + (1 << (g - 1))) >> g if g > 0 else y_old
    return y_new, min(max(y_out, 0), 1 << fo)


def trace_trajectory(ent):
    """The stored trace values Y_0 = 2^W, Y_1, ... of one trajectory after a set, up to the first value that a decay
    no longer changes (the fixed point; 0 with rounding 'ceil'), from the model's step function."""
    p = ent["params"]
    Y = [1 << ent["W"]]
    while True:
        nxt = int(M.shift_decay_step(Y[-1], p["k"], p["rounding"]))
        if nxt == Y[-1]:
            return Y
        Y.append(nxt)


# ---- the generator's vectors

def read_words(path, count=None):
    words = [int(w, 16) for w in open(path).read().split()]
    if not words or (count is not None and len(words) != count):
        raise SystemExit("%s: %d words, expected %s" % (path, len(words), count))
    return words


def read_vectors(ent):
    """The vector file of the unit as a list of integers (one word per line)."""
    return read_words(os.path.join(ROOT, ent["vec"]), ent["n_vec"])


def split_nv(ent, words):
    """pipe/iter vectors {n, y} -> (n array, y array)."""
    yb = ybits(ent)
    w = np.asarray(words, dtype=np.int64)
    return w >> yb, w & ((1 << yb) - 1)


def split_trace(ent, words):
    """trace vectors {set, decay, y_new, y_out} -> list of tuples."""
    W, yb = ent["W"], ybits(ent)
    return [((w >> (W + yb + 2)) & 1, (w >> (W + yb + 1)) & 1, (w >> yb) & ((1 << (W + 1)) - 1), w & ((1 << yb) - 1))
            for w in words]


def check_against_vectors(ent):
    """Require the model to reproduce every vector of the unit's file (and every step count of a unit with a
    data-dependent latency). Returns the number of vectors compared."""
    words = read_vectors(ent)
    if ent["protocol"] == "trace":
        mem = 1 << ent["W"]
        for i, (st, dc, yn, yo) in enumerate(split_trace(ent, words)):
            y_new, y_out = trace_step(ent, mem, st, dc)
            if (y_new, y_out) != (yn, yo):
                raise SystemExit("%s: vector %d of %s is (y_new %d, y_out %d), the model gives (%d, %d)"
                                 % (ent["name"], i, ent["vec"], yn, yo, y_new, y_out))
            mem = y_new
        return len(words)
    n, y = split_nv(ent, words)
    ym = y_of_n(ent, n)
    bad = np.nonzero(ym != y)[0]
    if bad.size:
        i = int(bad[0])
        raise SystemExit("%s: %d of %d vectors of %s differ from the model of today (first: n = %d, file y = %d, "
                         "model y = %d): the model changed after the RTL was generated"
                         % (ent["name"], bad.size, len(words), ent["vec"], n[i], y[i], ym[i]))
    if ent.get("variable_latency"):
        steps = np.asarray(read_words(os.path.join(ROOT, ent["vec_steps"]), len(words)), dtype=np.int64)
        lat = latency_of_n(ent, n)
        bad = np.nonzero(lat != steps + int(ent["latency_overhead"]))[0]
        if bad.size:
            i = int(bad[0])
            raise SystemExit("%s: %d step counts of %s differ from the model with the underflow rule (first: n = %d, "
                             "file %d, model %d)" % (ent["name"], bad.size, ent["vec_steps"], n[i], steps[i],
                                                     lat[i] - int(ent["latency_overhead"])))
    return len(words)
