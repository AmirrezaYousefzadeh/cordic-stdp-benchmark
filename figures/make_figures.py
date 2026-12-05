"""All figures of the paper, from the result files of the repository. Usage: python -I figures/make_figures.py
Writes PDF (and PNG previews) to paper/figs/ and figures/out/. Each figure is skipped when its input is missing.

One color per unit in every figure:
  Table gray, Cordic blue, Recode orange, Const green, Base2 brown, Shift purple, floating point black.
"""
import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = [os.path.join(ROOT, "paper", "figs"), os.path.join(ROOT, "figures", "out")]
COL = {"table": "#555555", "cordic": "#1f77b4", "cordicdef": "#6baed6", "recode": "#ff7f0e", "const": "#2ca02c",
       "const2": "#98df8a", "base2": "#8c564b", "shift": "#9467bd", "float": "#000000", "bias": "#d62728"}
plt.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "axes.spines.top": False, "axes.spines.right": False,
                     "pdf.fonttype": 42, "font.family": "DejaVu Sans", "lines.linewidth": 1.2,
                     "lines.markersize": 4})
W1, W2 = 3.45, 7.1      # one-column and two-column widths in inches


def save(fig, name):
    for d in OUT:
        os.makedirs(d, exist_ok=True)
        fig.savefig(os.path.join(d, name + ".pdf"), bbox_inches="tight", pad_inches=0.02)
    fig.savefig(os.path.join(OUT[1], name + ".png"), dpi=200, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print("wrote", name)


def load_paired(camp):
    p = os.path.join(ROOT, "results", camp, "paired.json")
    return json.load(open(p)) if os.path.exists(p) else None


# ------------------------------------------------------------------------------------------------------------------
# Fig. accuracy against output precision, per unit (difference to the floating-point reference, paired)
# ------------------------------------------------------------------------------------------------------------------
SERIES = [("lut", "Table", "table", "o", "-"), ("c1min", "Cordic, smallest", "cordic", "s", "-"),
          ("c1def", "Cordic, default", "cordicdef", "s", "--"), ("c2min", "Recode", "recode", "^", "-"),
          ("c3full", "Const, full", "const", "D", "-"), ("c3t2", "Const, 2 terms", "const2", "D", "--"),
          ("b4min", "Base2", "base2", "v", "-")]


def fig_accuracy(pj):
    fig, axes = plt.subplots(1, 2, figsize=(W2, 2.3), sharey=True)
    for ax, (rule, title) in zip(axes, (("E", "Exponential weight dependence, rule (7)"),
                                        ("P", "Power-law weight dependence, rule (6)"))):
        ref = pj.get(f"{rule}_float")
        if not ref:
            continue
        for j, (key, lab, col, mk, ls) in enumerate(SERIES):
            xs, ys, lo, hi = [], [], [], []
            for fo in (2, 3, 4, 6, 8):
                e = pj.get(f"{rule}_{key}_fo{fo}")
                if e and "diff" in e:
                    xs.append(fo + (j - 3) * 0.07)
                    ys.append(e["diff"]); lo.append(e["diff"] - e["ci"][0]); hi.append(e["ci"][1] - e["diff"])
            if xs:
                ax.errorbar(xs, ys, yerr=[lo, hi], color=COL[col], marker=mk, ls=ls, label=lab, capsize=1.5,
                            elinewidth=0.7)
        ax.axhline(0, color="k", lw=0.7)
        ax.set_title(f"{title}\nfloating point: {ref['mean']:.1f} %", fontsize=7.5)
        ax.set_xlabel("output fraction bits of the trace unit")
        ax.set_xticks([2, 3, 4, 6, 8])
    axes[0].set_ylabel("accuracy difference to\nfloating point (points)")
    axes[0].legend(ncol=2, frameon=False, loc="lower right")
    save(fig, "accuracy_vs_bits")


# ------------------------------------------------------------------------------------------------------------------
# Fig. accuracy difference against the bias of the unit (all trace units of the campaign)
# ------------------------------------------------------------------------------------------------------------------
def fig_bias(pj):
    fig, axes = plt.subplots(1, 2, figsize=(W1, 2.0), sharey=True, gridspec_kw={"wspace": 0.08})
    groups = [("lut_", "Table", "table", "o"), ("c1", "Cordic", "cordic", "s"), ("c2", "Recode", "recode", "^"),
              ("c3", "Const", "const", "D"), ("b4", "Base2", "base2", "v"), ("lutbias", "Table, shifted rounding",
                                                                             "bias", "X")]
    for ax, rule in zip(axes, ("E", "P")):
        for pre, lab, col, mk in groups:
            xs, ys = [], []
            for cfg, e in pj.items():
                if not cfg.startswith(f"{rule}_{pre}") or "diff" not in e or not e.get("pre_unit_stats"):
                    continue
                fo = e["args"]["pre_fo"]
                xs.append(e["pre_unit_stats"]["bias_2tau"] / 2 ** fo * 100)
                ys.append(e["diff"])
            if xs:
                ax.scatter(xs, ys, s=14, color=COL[col], marker=mk, label=lab, zorder=3)
        ax.axhline(0, color="k", lw=0.6)
        ax.axvline(0, color="k", lw=0.6)
        ax.set_xlabel("bias of the unit\n(% of full scale)")
        ax.text(0.04, 0.04, "rule (7)" if rule == "E" else "rule (6)", transform=ax.transAxes, fontsize=7.5,
                va="bottom", ha="left")
    axes[0].set_ylabel("accuracy difference to\nfloating point (points)")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, frameon=False, loc="lower center", bbox_to_anchor=(0.5, 0.9), ncol=3, handletextpad=0.2,
               columnspacing=1.0)
    save(fig, "accuracy_vs_bias")


# ------------------------------------------------------------------------------------------------------------------
# Fig. the shift-decay trace: rounding of the decrement and register width
# ------------------------------------------------------------------------------------------------------------------
def fig_shift(pj):
    fig, ax = plt.subplots(figsize=(W1, 2.0))
    for j, (rnd, mk, ls) in enumerate((("floor", "v", ":"), ("round", "o", "--"), ("ceil", "^", "-"))):
        xs, ys, lo, hi = [], [], [], []
        for w in (6, 8, 10, 12):
            e = pj.get(f"E_b2{rnd}_w{w}")
            if e and "diff" in e:
                xs.append(w + (j - 1) * 0.12)
                ys.append(e["diff"]); lo.append(e["diff"] - e["ci"][0]); hi.append(e["ci"][1] - e["diff"])
        if xs:
            ax.errorbar(xs, ys, yerr=[lo, hi], color=COL["shift"], marker=mk, ls=ls, capsize=1.5, elinewidth=0.7,
                        label=f"decrement rounded {'down' if rnd == 'floor' else 'to nearest' if rnd == 'round' else 'up'}")
    ax.axhline(0, color="k", lw=0.7)
    ax.set_xticks([6, 8, 10, 12])
    ax.set_xlabel("fraction bits of the trace register")
    ax.set_ylabel("accuracy difference to\nfloating point (points)")
    ax.legend(frameon=False)
    save(fig, "shift_decay")


# ------------------------------------------------------------------------------------------------------------------
# Fig. accuracy of the floating-point reference against the time constant of the trace (campaign e9_tau)
# ------------------------------------------------------------------------------------------------------------------
def fig_tau(pt):
    fig, ax = plt.subplots(figsize=(W1, 1.9))
    for rule, lab, mk, col in (("E", "rule (7)", "o", "#000000"), ("P", "rule (6)", "s", "#7f7f7f")):
        xs, ys, sd = [], [], []
        for tau in (8, 12, 14, 16, 18, 20, 24, 32):
            e = pt.get(f"{rule}_tau{tau}")
            if e:
                xs.append(tau); ys.append(e["mean"]); sd.append(e["sd"])
        ax.errorbar(xs, ys, yerr=sd, marker=mk, color=col, label=lab, capsize=1.5, elinewidth=0.7)
    ax.axvline(16, color="#d62728", lw=0.8, ls=":")
    ax.text(16.3, 53, "this work", color="#d62728", fontsize=7)
    ax.set_xlabel("time constant of the trace (ms)")
    ax.set_ylabel("test accuracy (%)")
    ax.set_xticks([8, 12, 16, 20, 24, 32])
    ax.legend(frameon=False, loc="lower left")
    save(fig, "accuracy_vs_tau")


# ------------------------------------------------------------------------------------------------------------------
# Hardware figures (results/hw/summary.csv)
# ------------------------------------------------------------------------------------------------------------------
def load_hw():
    p = os.path.join(ROOT, "results", "hw", "summary.csv")
    if not os.path.exists(p):
        return None
    return list(csv.DictReader(open(p)))


def main():
    pj = load_paired("e6_paper")
    if pj:
        fig_accuracy(pj)
        fig_bias(pj)
        fig_shift(pj)
    else:
        print("no e6_paper/paired.json")
    pt = load_paired("e9_tau")
    if pt:
        fig_tau(pt)


if __name__ == "__main__":
    main()
