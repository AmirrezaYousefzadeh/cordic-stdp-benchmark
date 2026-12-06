#!/usr/bin/env python3
"""Stimulus and expected outputs of one unit for the gate-level testbenches (flow/tb/tb_gl_*.v).

Usage: stim.py <module> <out dir> [--manifest rtl/gen/manifest.json] [--ops 2000] [--idle 1000] [--seed 20261204]

Writes three sequences, one record per line (hex), and stim.json (counts, operand statistics, the model call):
  verify.hex   the unit's exhaustive vectors (tb/vec/<module>.hex) through its real handshake, as the RTL
               testbenches apply them: all vectors back to back, then all again in a permuted order with random idle
               cycles (and, for the iterative units, random start pulses and random inputs while busy);
  active.hex   the power window: 16 warm-up operations, then M operations back to back between the window marks,
               then 8 more (the window is cut out of a stream in steady state);
  idle.hex     the idle window: 16 warm-up operations, then the unit left idle (clock running, no valid or start,
               inputs held) for N cycles between the window marks.
Every expected output comes from the golden model (flow/golden.py); the model must also reproduce every vector of
the unit's vector file, or this script stops.

Operands of the power window, sampled i.i.d. with a fixed seed (one function per role, OPERANDS below):
  r1     dt from flow/operands/r1_dt_hist.json, restricted to dt < 256 (larger dt are expired and never reach the
         unit) and to the unit's input bus;
  r2     the weight code from flow/operands/r2_wcode_hist.json (0 .. 256);
  mul    the trace multiplier's packed operands n = {X, e}: e from a dt drawn as for r1, X uniform in [1, 3) x 2^Fo;
  sq     the squaring units: the recorded neuron stream results/neuron/operands_v_F<Fo>.json, in order (not random);
         with SQ_SHUFFLE=1 in the environment the same values in random order (a sensitivity run, tag m1s)
  other  (r3, ...) uniform over the whole input bus.
All units of one role get the same operand stream. Trace units (protocol trace) are driven with trajectories: set,
then decay step by step until a decay no longer changes the stored value, repeatedly, M decays in total.

Record formats, most significant field first (widths in bits):
  pipe   wend 1, wstart 1, in_valid 1, n NB, y FO+1                       one record per clock cycle
  iter   wend 1, wstart 1, idle 1, junk 1, rndn 1, gap 16, lat 8, n NB, y FO+1    one record per operation
         idle = 1: no operation, `gap` idle cycles. Otherwise: start with n, expected result y after `lat` cycles
         (0: not checked), then `gap` idle cycles; junk: random start pulses while busy; rndn: random n while busy
         and while idle (otherwise n is held)
  trace  wend 1, wstart 1, set 1, decay 1, y_old W+1, y_new W+1, y_out FO+1    one record per clock cycle
wstart: the power window starts in the cycle in which this record is applied; wend: it ends in the cycle in which
this record is applied (the record itself is outside the window).
"""
import argparse
import hashlib
import json
import os
import random
import sys

import numpy as np

FLOW = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, FLOW)
import golden  # noqa: E402

WARMUP = 16          # operations before the window
COOLDOWN = 8         # operations after the window
SETTLE = 4           # extra idle cycles between the last warm-up result and the idle window


# ----------------------------------------------------------------------------------------------------------------
# operand streams of the power window, one function per role: (entry, rng, count) -> (int array, description)
# ----------------------------------------------------------------------------------------------------------------

def _hist(name):
    d = json.load(open(os.path.join(FLOW, "operands", name)))
    return np.asarray(d["hist"], dtype=np.float64), d


def operands_r1(ent, rng, count):
    hist, d = _hist("r1_dt_hist.json")
    top = min(256, 1 << ent["NB"])
    p = hist[:top] / hist[:top].sum()
    return rng.choice(top, size=count, p=p), {
        "distribution": "flow/operands/r1_dt_hist.json restricted to dt < %d" % top, "source": d["source"],
        "share_of_all_evaluations": float(hist[:top].sum() / hist.sum())}


def operands_r2(ent, rng, count):
    hist, d = _hist("r2_wcode_hist.json")
    top = min(len(hist), 1 << ent["NB"])
    p = hist[:top] / hist[:top].sum()
    return rng.choice(top, size=count, p=p), {
        "distribution": "flow/operands/r2_wcode_hist.json, codes 0 .. %d" % (top - 1), "source": d["source"],
        "share_of_all_evaluations": float(hist[:top].sum() / hist.sum())}


def operands_uniform(ent, rng, count):
    top = 1 << ent["NB"]
    return rng.integers(0, top, size=count), {"distribution": "uniform over 0 .. %d (the whole input bus)" % (top - 1)}


def operands_mul(ent, rng, count):
    """Trace multiplier, n = {X, e}: e is the exactly rounded exponential code of a dt drawn as for role r1 (so the dt
    stream is that of the r1 units), with the manifest's r1 constant c; X is uniform in [1, 3) x 2^Fo."""
    hist, d = _hist("r1_dt_hist.json")
    fo, c = ent["fo"], ent["_r1_c"]
    p = hist[:256] / hist[:256].sum()
    dt = rng.choice(256, size=count, p=p)
    e = golden.M.ref_exp(dt, c, fo)
    X = rng.integers(1 << fo, 3 << fo, size=count)
    return (X << (fo + 1)) | e, {
        "distribution": "n = {X, e}: e = ref_exp(dt, c = %r, Fo) with dt from flow/operands/r1_dt_hist.json (dt < 256); "
                        "X uniform in [2^Fo, 3 x 2^Fo)" % c, "source": d["source"]}


def operands_sq(ent, rng, count):
    """Squaring units: the membrane-potential codes that enter the unit in consecutive time steps of a regular-spiking
    neuron (results/neuron/operands_v_F<Fo>.json, key `bus`), replayed in order and cycled; not random."""
    path = os.path.join(golden.ROOT, "results", "neuron", "operands_v_F%d.json" % ent["fo"])
    d = json.load(open(path))
    if d.get("NB") != ent["NB"]:
        sys.exit("stim.py: %s is for a %s-bit bus, %s has %d bits" % (path, d.get("NB"), ent["name"], ent["NB"]))
    stream = np.resize(np.asarray(d["bus"], dtype=np.int64), count)
    shuffled = os.environ.get("SQ_SHUFFLE") == "1"       # sensitivity run: the same values in random order
    if shuffled:
        stream = rng.permutation(stream)
    return stream, {
        "distribution": "results/neuron/operands_v_F%d.json, the first %d of its %d consecutive steps%s%s"
                        % (ent["fo"], min(count, len(d["bus"])), len(d["bus"]),
                           ", cycled" if count > len(d["bus"]) else "",
                           "; in random order (SQ_SHUFFLE=1)" if shuffled else ""),
        "source": d.get("source")}


OPERANDS = {"r1": operands_r1, "r2": operands_r2, "mul": operands_mul, "sq": operands_sq}


def operand_stream(ent, seed, count):
    fn = OPERANDS.get(ent["role"], operands_uniform)
    n, info = fn(ent, np.random.default_rng(seed), count)
    n = np.asarray(n, dtype=np.int64)
    info.update(function=fn.__name__, seed=seed, count=int(count))
    return n, info


# ----------------------------------------------------------------------------------------------------------------
# records
# ----------------------------------------------------------------------------------------------------------------

class Seq:
    """A list of records with named fields, written as fixed-width hex words."""

    def __init__(self, fields):
        self.fields = fields                    # (name, width), most significant first
        self.width = sum(w for _, w in fields)
        self.recs = []

    def add(self, **kw):
        word = 0
        for name, w in self.fields:
            v = int(kw.pop(name, 0))
            if not 0 <= v < (1 << w):
                raise ValueError("field %s = %d does not fit in %d bits" % (name, v, w))
            word = (word << w) | v
        if kw:
            raise ValueError("unknown fields %s" % sorted(kw))
        self.recs.append(word)

    def mark(self, index, name):
        """Set a one-bit field of an existing record."""
        shift = 0
        for fname, w in reversed(self.fields):
            if fname == name:
                self.recs[index] |= 1 << shift
                return
            shift += w
        raise KeyError(name)

    def write(self, path):
        nd = (self.width + 3) // 4
        with open(path, "w") as fh:
            fh.write("".join("%0*x\n" % (nd, w) for w in self.recs))
        return hashlib.sha256(open(path, "rb").read()).hexdigest()


def pipe_fields(ent):
    return [("wend", 1), ("wstart", 1), ("in_valid", 1), ("n", ent["NB"]), ("y", golden.ybits(ent))]


def iter_fields(ent):
    return [("wend", 1), ("wstart", 1), ("idle", 1), ("junk", 1), ("rndn", 1), ("gap", 16), ("lat", 8),
            ("n", ent["NB"]), ("y", golden.ybits(ent))]


def trace_fields(ent):
    return [("wend", 1), ("wstart", 1), ("set", 1), ("decay", 1), ("y_old", ent["W"] + 1),
            ("y_new", ent["W"] + 1), ("y_out", golden.ybits(ent))]


# ----------------------------------------------------------------------------------------------------------------
# pipe: single-cycle and unrolled units (in_valid, n -> out_valid, y; one result per cycle)
# ----------------------------------------------------------------------------------------------------------------

def pipe_sequences(ent, a):
    nv, yv = golden.split_nv(ent, golden.read_vectors(ent))
    NV, NB, lat = len(nv), ent["NB"], ent["latency"]
    rnd = random.Random(a.seed)
    ver = Seq(pipe_fields(ent))
    for i in range(NV):                                   # phase A: every vector, back to back
        ver.add(in_valid=1, n=nv[i], y=yv[i])
    for i in range(NV):                                   # phase B: permuted, with random idle cycles and random n
        idx = (i * 37 + 11) % NV
        if rnd.randrange(4) == 0:
            for _ in range(1 + rnd.randrange(3)):
                ver.add(in_valid=0, n=rnd.randrange(1 << NB))
        ver.add(in_valid=1, n=nv[idx], y=yv[idx])
    n, info = operand_stream(ent, a.seed, WARMUP + a.ops + COOLDOWN)
    y = golden.y_of_n(ent, n)
    act = Seq(pipe_fields(ent))
    for i in range(len(n)):
        act.add(in_valid=1, n=n[i], y=y[i])
    act.mark(WARMUP, "wstart")
    act.mark(WARMUP + a.ops, "wend")
    idl = Seq(pipe_fields(ent))
    for i in range(WARMUP):
        idl.add(in_valid=1, n=n[i], y=y[i])
    hold = n[WARMUP - 1]
    for _ in range(lat + SETTLE + a.idle + 2):
        idl.add(in_valid=0, n=hold)
    idl.mark(WARMUP + lat + SETTLE, "wstart")
    idl.mark(WARMUP + lat + SETTLE + a.idle, "wend")
    return {"verify": (ver, {"results": 2 * NV, "operations": 2 * NV}),
            "active": (act, {"results": len(n), "operations": len(n), "window_ops": a.ops,
                             "window_cycles": a.ops}),
            "idle": (idl, {"results": WARMUP, "operations": WARMUP, "window_ops": 0, "window_cycles": a.idle})}, \
        info, n[WARMUP:WARMUP + a.ops]


# ----------------------------------------------------------------------------------------------------------------
# iter: iterative units (start, n -> busy, done, y)
# ----------------------------------------------------------------------------------------------------------------

def iter_sequences(ent, a):
    nv, yv = golden.split_nv(ent, golden.read_vectors(ent))
    NV = len(nv)
    lv = golden.latency_of_n(ent, nv)                     # per operation; 0: unknown, not checked
    rnd = random.Random(a.seed)
    ver = Seq(iter_fields(ent))
    for i in range(NV):                                   # phase A: in order, back to back (n random while busy)
        ver.add(n=nv[i], y=yv[i], lat=lv[i], rndn=1, gap=2 if i == NV - 1 else 0)
    for i in range(NV):                                   # phase B: permuted, random gaps, junk starts while busy
        idx = (i * 37 + 11) % NV
        ver.add(n=nv[idx], y=yv[idx], lat=lv[idx], rndn=1, junk=rnd.randrange(2),
                gap=rnd.randrange(4) + (2 if i == NV - 1 else 0))
    n, info = operand_stream(ent, a.seed, WARMUP + a.ops + COOLDOWN)
    y = golden.y_of_n(ent, n)
    lat = golden.latency_of_n(ent, n)
    act = Seq(iter_fields(ent))
    for i in range(len(n)):
        act.add(n=n[i], y=y[i], lat=lat[i], gap=2 if i == len(n) - 1 else 0)
    act.mark(WARMUP, "wstart")
    act.mark(WARMUP + a.ops, "wend")
    idl = Seq(iter_fields(ent))
    for i in range(WARMUP):
        idl.add(n=n[i], y=y[i], lat=lat[i])
    hold = n[WARMUP - 1]
    idl.add(idle=1, gap=SETTLE, n=hold)
    idl.add(idle=1, gap=a.idle, n=hold, wstart=1)
    idl.add(idle=1, gap=2, n=hold, wend=1)
    wl = lat[WARMUP:WARMUP + a.ops]                       # back to back: one operation every `lat` cycles
    info["window_latency"] = {"min": int(wl.min()), "max": int(wl.max()), "mean": float(wl.mean())}
    return {"verify": (ver, {"results": 2 * NV, "operations": 2 * NV}),
            "active": (act, {"results": len(n), "operations": len(n), "window_ops": a.ops,
                             "window_cycles": int(wl.sum()) if wl.all() else None}),
            "idle": (idl, {"results": WARMUP, "operations": WARMUP, "window_ops": 0, "window_cycles": a.idle})}, \
        info, n[WARMUP:WARMUP + a.ops]


# ----------------------------------------------------------------------------------------------------------------
# trace: shift-decay trace update (y_old, set, decay -> y_new, y_out; the testbench is the trace memory)
# ----------------------------------------------------------------------------------------------------------------

def trace_sequences(ent, a):
    ver = Seq(trace_fields(ent))
    mem = 1 << ent["W"]
    for st, dc, yn, yo in golden.split_trace(ent, golden.read_vectors(ent)):
        ver.add(set=st, decay=dc, y_old=mem, y_new=yn, y_out=yo)
        mem = yn
    traj = golden.trace_trajectory(ent)
    L = len(traj) - 1                                     # decays of one trajectory that change the value

    def play(seq, mem, st, dc):
        y_new, y_out = golden.trace_step(ent, mem, st, dc)
        seq.add(set=st, decay=dc, y_old=mem, y_new=y_new, y_out=y_out)
        return y_new

    act = Seq(trace_fields(ent))
    mem = 1 << ent["W"]
    mem = play(act, mem, 1, 0)                            # warm-up: a set and WARMUP - 1 decays
    for _ in range(WARMUP - 1):
        mem = play(act, mem, 0, 1)
    w0, decays, sets = len(act.recs), 0, 0
    while decays < a.ops:                                 # the window: whole trajectories, the last one cut at M
        mem = play(act, mem, 1, 0)
        sets += 1
        for _ in range(min(L, a.ops - decays)):
            mem = play(act, mem, 0, 1)
            decays += 1
    w1 = len(act.recs)
    for _ in range(COOLDOWN):
        mem = play(act, mem, 0, 1)
    act.mark(w0, "wstart")
    act.mark(w1, "wend")
    idl = Seq(trace_fields(ent))
    mem = 1 << ent["W"]
    mem = play(idl, mem, 1, 0)
    for _ in range(WARMUP - 1):
        mem = play(idl, mem, 0, 1)
    for _ in range(1 + SETTLE + a.idle + 2):
        mem = play(idl, mem, 0, 0)
    idl.mark(WARMUP + 1 + SETTLE, "wstart")
    idl.mark(WARMUP + 1 + SETTLE + a.idle, "wend")
    info = {"function": "trajectories", "distribution": "set, then %d decays (until a decay no longer changes the "
            "stored value), repeated; the last trajectory is cut at M decays" % L, "trajectory_decays": L,
            "count": len(act.recs)}
    return {"verify": (ver, {"results": len(ver.recs), "operations": len(ver.recs)}),
            "active": (act, {"results": len(act.recs), "operations": len(act.recs), "window_ops": decays,
                             "window_sets": sets, "window_cycles": w1 - w0}),
            "idle": (idl, {"results": len(idl.recs), "operations": len(idl.recs), "window_ops": 0,
                           "window_cycles": a.idle})}, info, None


PROTOCOLS = {"pipe": pipe_sequences, "iter": iter_sequences, "trace": trace_sequences}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module")
    ap.add_argument("out")
    ap.add_argument("--manifest", default=os.path.join(golden.ROOT, "rtl", "gen", "manifest.json"))
    ap.add_argument("--ops", type=int, default=2000, help="M: operations in the active window")
    ap.add_argument("--idle", type=int, default=1000, help="clock cycles of the idle window")
    ap.add_argument("--seed", type=int, default=20261204)
    a = ap.parse_args()
    ent, man = golden.load_entry(a.manifest, a.module)
    if ent["protocol"] not in PROTOCOLS:
        sys.exit("stim.py: no sequence generator for protocol '%s': add one to PROTOCOLS" % ent["protocol"])
    r1_c = sorted({e["c"] for e in man["modules"] if e["role"] == "r1" and e["protocol"] != "trace"})
    ent["_r1_c"] = r1_c[0] if len(r1_c) == 1 else None
    if ent["role"] == "mul" and ent["_r1_c"] is None:
        sys.exit("stim.py: role mul needs one r1 constant c in the manifest, found %s" % r1_c)
    n_checked = golden.check_against_vectors(ent)
    seqs, info, window_operands = PROTOCOLS[ent["protocol"]](ent, a)
    os.makedirs(a.out, exist_ok=True)
    meta = {"module": ent["name"], "protocol": ent["protocol"], "role": ent["role"], "seed": a.seed,
            "golden_model_call": golden.call_text(ent), "model_sha256": golden.model_sha256(), "c": ent.get("c"),
            "manifest": os.path.abspath(a.manifest), "manifest_sha256": golden.sha256_file(a.manifest),
            "model_sha256_of_the_rtl_generation": man.get("model_sha256"),
            "vectors_reproduced_by_the_model": n_checked, "operands": info, "sequences": {}}
    if window_operands is not None:
        meta["operands"].update(window_mean=float(np.mean(window_operands)), window_min=int(window_operands.min()),
                                window_max=int(window_operands.max()),
                                window_distinct=int(len(np.unique(window_operands))))
    for name, (seq, counts) in seqs.items():
        sha = seq.write(os.path.join(a.out, name + ".hex"))
        meta["sequences"][name] = dict(counts, records=len(seq.recs), record_bits=seq.width, sha256=sha)
    json.dump(meta, open(os.path.join(a.out, "stim.json"), "w"), indent=1)
    print("stim: %s (%s, %s): verify %d records, active %d records (%d operations in the window), idle %d records; "
          "model reproduces %d vectors" % (ent["name"], ent["protocol"], ent["role"],
                                           len(seqs["verify"][0].recs), len(seqs["active"][0].recs),
                                           seqs["active"][1]["window_ops"], len(seqs["idle"][0].recs), n_checked))


if __name__ == "__main__":
    main()
