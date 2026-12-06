"""Analyse one campaign: per configuration the test accuracy (mean, standard deviation), the paired difference to its
floating-point reference seed by seed (mean, 95 % confidence interval from the t distribution, two-sided paired t-test),
the error statistics of the unit tables used, and the event counts per training example.

Usage: python -I testbed/analyze.py results/<campaign> [REF=prefix ...]
Default references: configurations starting with "E_" or "W_" are compared with E_float, those starting with "P_"
with P_float. Writes <campaign>/PAIRED.md and <campaign>/paired.json.
"""
import glob
import json
import os
import re
import sys

import numpy as np
from scipy import stats

EVENT_KEYS = ["input_spikes", "exc_spikes", "steps", "presentations", "pre_upd", "pre_eval", "pre_eval_live",
              "post_learn", "post_read", "post_read_live", "wupd", "w_eval", "decay_nz"]


def load(d):
    runs = {}
    for f in sorted(glob.glob(os.path.join(d, "*.json"))):
        if os.path.basename(f) in ("paired.json",):
            continue
        r = json.load(open(f))
        if "acc_test" not in r:
            continue
        m = re.match(r"(.+)_s(\d+)$", r["name"])
        runs.setdefault(m.group(1), {})[int(m.group(2))] = r
    return runs


def main():
    d = sys.argv[1]
    refs = [("E_float", "E_"), ("E_float", "W_"), ("P_float", "P_")]
    if len(sys.argv) > 2:
        refs = [tuple(a.split("=")) for a in sys.argv[2:]]
    runs = load(d)
    out = {}
    for cfg, rs in runs.items():
        ref = next((r for r, p in refs if cfg.startswith(p) and r in runs), None)
        seeds = sorted(rs)
        acc = np.array([rs[s]["acc_test"] * 100 for s in seeds])
        e = dict(config=cfg, n=len(seeds), seeds=seeds, acc=acc.tolist(), mean=float(acc.mean()),
                 sd=float(acc.std(ddof=1)) if len(acc) > 1 else 0.0, ref=ref,
                 args=rs[seeds[0]]["args"], pre_unit_stats=rs[seeds[0]].get("pre_unit_stats"),
                 w_unit_stats=rs[seeds[0]].get("w_unit_stats"))
        ntrain = rs[seeds[0]]["args"]["train"]
        e["events_per_example"] = {k: float(np.mean([rs[s]["stats_train"].get(k, 0) for s in seeds])) / ntrain
                                   for k in EVENT_KEYS}
        e["xmax"] = float(max(rs[s]["stats_train"].get("xmax", 0) for s in seeds)) / 1024.0
        e["minutes"] = float(np.mean([sum(rs[s]["seconds"].values()) for s in seeds])) / 60.0
        if ref and ref != cfg:
            common = sorted(set(seeds) & set(runs[ref]))
            a = np.array([rs[s]["acc_test"] * 100 for s in common])
            b = np.array([runs[ref][s]["acc_test"] * 100 for s in common])
            diff = a - b
            n = len(diff)
            if n > 1:
                se = diff.std(ddof=1) / np.sqrt(n)
                h = float(stats.t.ppf(0.975, n - 1) * se)
                p = float(stats.ttest_rel(a, b).pvalue) if diff.std(ddof=1) > 0 else 1.0
                e.update(diff=float(diff.mean()), ci=[float(diff.mean() - h), float(diff.mean() + h)], p=p,
                         n_paired=n)
        out[cfg] = e
    json.dump(out, open(os.path.join(d, "paired.json"), "w"), indent=1)
    with open(os.path.join(d, "PAIRED.md"), "w") as f:
        f.write("| configuration | n | accuracy % (mean ± sd) | vs reference (pp) | 95 % CI | p | unit max err | "
                "unit bias (2 tau) | reference |\n|---|---|---|---|---|---|---|---|---|\n")
        for cfg in sorted(out):
            e = out[cfg]
            us = e["pre_unit_stats"] or e["w_unit_stats"]
            ue = f"{us['max_abs']}" if us else ""
            ub = f"{us['bias_2tau']:+.3f}" if us else ""
            if "diff" in e:
                f.write(f"| {cfg} | {e['n']} | {e['mean']:.2f} ± {e['sd']:.2f} | {e['diff']:+.2f} | "
                        f"[{e['ci'][0]:+.2f}, {e['ci'][1]:+.2f}] | {e['p']:.3f} | {ue} | {ub} | {e['ref']} |\n")
            else:
                f.write(f"| **{cfg}** | {e['n']} | {e['mean']:.2f} ± {e['sd']:.2f} | – | – | – | {ue} | {ub} | – |\n")
    print(f"{len(out)} configurations -> {d}/PAIRED.md, paired.json")


if __name__ == "__main__":
    main()
