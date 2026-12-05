#!/usr/bin/env python3
"""Collect the facts of one measurement (flow/measure_unit.sh) into <out dir>/measure.json and check them.

Usage: power_summary.py <module> <run dir> <tbcheck work dir> <out dir> [--manifest M] [--gls-seconds N] [--seconds N]

Energy definition (tt, 1.8 V, 25 C, the simulated clock period):
  active window  T cycles between the window marks, holding M operations applied back to back
                 P_active = internal + switching + leakage (OpenSTA, measured per-pin activities)
                 E_dyn_per_op = (internal + switching) x T x period / M;   cycles_per_op = T / M
  idle window    clock running, no operation, inputs held: idle dynamic power (what clock gating would remove) and
                 leakage power
Also: power by cell class (flip-flops, clock buffers, hold buffers, other buffers the flow inserted, logic, physical
cells), the leakage of the decap cells (the endcaps) apart from the logic's, and the energy that the output ports
would spend on the SDC's output load (the power analysis itself leaves the ports unloaded).
Exit status 1 when a check of the sky130 notes' section 10 that belongs to the measurement fails.
"""
import argparse
import glob
import json
import os
import re
import sys

FLOW = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(FLOW, "tools"))
from root_clock_correction import read_netlist, read_report  # noqa: E402

PHYS = re.compile(r"sky130_fd_sc_\w+__(fill|tapvpwrvgnd|decap|diode)")
FLOP = re.compile(r"sky130_fd_sc_\w+__(df|edf|sdf|sedf)")
LATCH = re.compile(r"sky130_fd_sc_\w+__(dl[xr]|dlclkp|sdlclkp|lpflow_inputisolatch)")
OUT_PINS = ("X", "Y", "Q", "Q_N", "COUT", "SUM", "GCLK", "HI", "LO")
VDD = 1.8


def liberty_areas(path):
    areas, cell = {}, None
    for line in open(path, errors="ignore"):
        m = re.match(r'\s*cell\s*\(\s*"?([\w$]+)"?\s*\)', line)
        if m:
            cell = m.group(1)
            continue
        if cell and cell not in areas:
            m = re.match(r"\s*area\s*:\s*([0-9.eE+-]+)", line)
            if m:
                areas[cell] = float(m.group(1))
    return areas


def classify(name, cell, synth_names):
    if PHYS.match(cell):
        return "decap_endcap" if "__decap" in cell else "physical_other"
    if FLOP.match(cell):
        return "flip_flops"
    if LATCH.match(cell):
        return "latches"
    if re.match(r"(clkbuf|clkload|delaybuf)", name):
        return "clock_buffers"
    if re.match(r"hold\d+$", name):
        return "hold_buffers"
    if name not in synth_names:
        return "repair_buffers"           # every other cell the flow inserted (fan-out, slew, capacitance, wire)
    return "logic"


def group_table(path):
    groups, total = {}, None
    for line in open(path):
        f = line.split()
        if len(f) >= 5 and f[0] in ("Sequential", "Combinational", "Clock", "Macro", "Pad", "Total"):
            vals = dict(zip(("internal", "switching", "leakage", "total"), (float(x) for x in f[1:5])))
            if f[0] == "Total":
                total = vals
            else:
                groups[f[0].lower()] = vals
    if total is None:
        raise SystemExit("no Total line in %s" % path)
    return groups, total


def toggles(path, scope):
    """Top-level variables of the unit: name -> list of (transitions, high time, bit)."""
    head, top = {}, {}
    prefix = scope + "/"
    for line in open(path):
        f = line.rstrip("\n").split("\t")
        if line.startswith("#"):
            head[f[0][1:]] = float(f[1])
        elif f[0].startswith(prefix) and "/" not in f[0][len(prefix):]:
            top.setdefault(f[0][len(prefix):], []).append((float(f[1]), float(f[2]), f[3] if len(f) > 3 else None))
    return head, top


def ports(netlist, top):
    text = open(netlist, errors="ignore").read()
    m = re.search(r"module\s+%s\s*\((.*?)\);(.*?)endmodule" % re.escape(top), text, re.S)
    body = m.group(2)
    ins = re.findall(r"^\s*input\s+(?:\[[^\]]+\]\s*)?(\w+)\s*;", body, re.M)
    outs = re.findall(r"^\s*output\s+(?:\[[^\]]+\]\s*)?(\w+)\s*;", body, re.M)
    return ins, outs


def pin_activities(path):
    """Annotated activity of every cell pin of the activity file: 'inst/pin' -> activity per cycle."""
    act = {}
    for line in open(path):
        m = re.match(r"__pin_act \{(.+)\} (\S+) (\S+)$", line)
        if m:
            act[m.group(1)] = float(m.group(2))
    return act


def window(out, q, scope, cells, synth_names, clock_ns, outs):
    sim = json.load(open(f"{out}/{q}.json"))
    w = sim["window"]
    head, top = toggles(f"{out}/toggles_{q}.tsv", scope)
    res = {"cycles": w["cycles"], "operations": w["ops"], "sets": w["sets"], "results_checked": sim.get("results_checked"),
           "start_ps": w["start_ps"], "end_ps": w["end_ps"]}
    problems = []
    if (head["time_min"], head["time_max"]) != (w["start_ps"], w["end_ps"]) or head["timescale_s"] != 1e-12:
        problems.append(f"{q}: the toggle file covers {head['time_min']:.0f}..{head['time_max']:.0f} ps, the window "
                        f"is {w['start_ps']}..{w['end_ps']} ps")
    res["duration_s"] = (head["time_max"] - head["time_min"]) * head["timescale_s"]
    clk = top.get("clk", [(0, 0, None)])[0]
    res["clock_transitions"] = clk[0]
    res["clock_duty_of_cycles"] = clk[0] / 2 / w["cycles"] if w["cycles"] else 0   # 1: the clock ran in every cycle
    if clk[0] != 2 * w["cycles"] or abs(res["duration_s"] - w["cycles"] * clock_ns * 1e-9) > 1e-15:
        problems.append(f"{q}: {clk[0]:.0f} clock transitions in a window of {w['cycles']} cycles")
    res["output_port_transitions"] = sum(t for name in outs for t, _, _ in top.get(name, []))
    res["input_port_transitions"] = sum(t for name, bits in top.items() if name not in outs and name != "clk"
                                        for t, _, _ in bits)
    groups, total = group_table(f"{out}/sta_{q}/power_vcd.rpt")
    res["power_W"], res["groups_W"] = total, groups
    inst = read_report(f"{out}/sta_{q}/power_vcd_by_instance.rpt")
    classes = {}
    for name, (cell, _) in cells.items():
        c = classes.setdefault(classify(name, cell, synth_names),
                               {"instances": 0, "internal": 0.0, "switching": 0.0, "leakage": 0.0})
        c["instances"] += 1
        if name in inst:
            for k, v in zip(("internal", "switching", "leakage"), inst[name][:3]):
                c[k] += v
    res["classes_W"] = classes
    missing = [n for n, (cell, _) in cells.items() if n not in inst and not PHYS.match(cell)]
    if missing:
        problems.append(f"{q}: {len(missing)} cells without a power entry, e.g. {missing[:3]}")
    s_int = sum(c["internal"] for c in classes.values())
    if abs(s_int - total["internal"]) > 1e-3 * max(total["internal"], 1e-12):
        problems.append(f"{q}: per-instance internal power sums to {s_int:.4e} W, the group table says {total['internal']:.4e} W")
    # active cells without power: a cell whose output toggles in the activity file must draw dynamic power
    act = pin_activities(f"{out}/activity_{q}.tcl")
    zero = sorted({p.rsplit("/", 1)[0] for p, a in act.items()
                   if a > 0 and p.rsplit("/", 1)[1] in OUT_PINS and p.rsplit("/", 1)[0] in inst
                   and inst[p.rsplit("/", 1)[0]][0] + inst[p.rsplit("/", 1)[0]][1] == 0})
    res["active_cells_at_zero_power"] = len(zero)
    if zero:
        problems.append(f"{q}: {len(zero)} cells with a toggling output and no dynamic power, e.g. {zero[:3]}")
    log = open(f"{out}/sta_{q}/sta.log", errors="ignore").read()
    res["spef_unmatched"] = len(re.findall(r"spef.*not found", log))
    boxes = sorted(set(re.findall(r"module (\S+) not found\.\s+Creating black box", log)))
    res["black_box_cells"] = boxes
    bad_boxes = [b for b in boxes if not PHYS.match(b)]
    if res["spef_unmatched"]:
        problems.append(f"{q}: {res['spef_unmatched']} unmatched SPEF entries in the power analysis")
    if bad_boxes:
        problems.append(f"{q}: cells without a liberty: {bad_boxes}")
    if "set_clock_sense" in log or "stop_propagation" in log:
        problems.append(f"{q}: clock propagation stopped in the power script")
    ann = open(f"{out}/sta_{q}/annotation.log").read()
    m = re.search(r"(\d+) pin activities annotated, (\d+) names not found as expected.*?(\d+) measured activities lost", ann, re.S)
    res["annotation"] = {"pin_activities_annotated": int(m.group(1)), "expected_not_found": int(m.group(2)),
                         "lost": int(m.group(3))} if m else {"unparsed": ann[:200]}
    if not m or int(m.group(3)) or not int(m.group(1)):
        problems.append(f"{q}: check_annotation: {ann.strip().splitlines()[0][:160] if ann.strip() else 'no output'}")
    m = re.search(r"annotated (\d+) pins, (\d+) input ports and (\d+) nets", log)
    res["annotation"]["sta_annotated"] = [int(x) for x in m.groups()] if m else None
    pn = open(f"{out}/pin_net_{q}.log").read()
    m = re.search(r"pin constant while net toggles: (\d+); net constant while pin toggles: (\d+)", pn)
    res["pin_net"] = {"pin_constant_net_toggles": int(m.group(1)), "net_constant_pin_toggles": int(m.group(2))} if m else None
    return res, problems


def timing(out, corner):
    d = f"{out}/timing_{corner}"
    t = json.load(open(f"{d}/timing.json"))
    cs = open(f"{d}/check_setup.rpt").read()
    m = re.search(r"There (?:is|are) (\d+) unclocked register/latch pins?", cs)
    t["unclocked_register_pins"] = int(m.group(1)) if m else 0
    m = re.search(r"There (?:is|are) (\d+) unconstrained endpoints?", cs)
    t["unconstrained_endpoints"] = int(m.group(1)) if m else 0
    t["check_setup_warnings"] = [l.strip() for l in cs.splitlines() if l.startswith("Warning")][:6]
    mp = open(f"{d}/clock_min_period.rpt").read()
    m = re.search(r"period_min\s*=\s*([0-9.eE+-]+)\s+fmax\s*=\s*([0-9.eE+-]+)", mp)
    t["min_period_reg2reg_ns"] = float(m.group(1)) if m else None
    t["fmax_MHz"] = 1e3 / t["min_period_ns"] if t["min_period_ns"] > 0 else None
    cp = open(f"{d}/critical_path.rpt").read()
    m0, m1 = re.search(r"Startpoint: (\S+)", cp), re.search(r"Endpoint: (\S+)", cp)
    t["critical_path"] = {"from": m0.group(1) if m0 else None, "to": m1.group(1) if m1 else None}
    log = open(f"{d}/sta.log", errors="ignore").read()
    t["spef_unmatched"] = len(re.findall(r"spef.*not found", log))
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module"), ap.add_argument("run"), ap.add_argument("tbw"), ap.add_argument("out")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--gls-seconds", type=int, default=0)
    ap.add_argument("--seconds", type=int, default=0)
    a = ap.parse_args()
    out, run, top = a.out, a.run, a.module
    resolved = json.load(open(f"{run}/resolved.json"))
    clock_ns = float(resolved["CLOCK_PERIOD"])
    libfile = [os.environ["LIB_SC"].split()[0]]          # the tt liberty the power analysis read
    areas = liberty_areas(libfile[0])
    cells = read_netlist(f"{out}/design.nl.v")
    synth = glob.glob(f"{run}/*-yosys-synthesis/{top}.nl.v")[0]
    synth_cells = read_netlist(synth)
    stim = json.load(open(f"{a.tbw}/stim/stim.json"))
    ins, outs = ports(f"{out}/design.nl.v", top)
    tb_top = {"pipe": "tb_gl_pipe", "iter": "tb_gl_iter", "trace": "tb_gl_trace"}[stim["protocol"]]
    problems = []

    # ---- cells and area (liberty areas; fill, tap, decap and diode cells apart)
    cls = {}
    for name, (cell, _) in cells.items():
        c = cls.setdefault(classify(name, cell, synth_cells), {"instances": 0, "area_um2": 0.0, "cell_types": {}})
        c["instances"] += 1
        c["area_um2"] += areas.get(cell, 0.0)
        c["cell_types"][cell] = c["cell_types"].get(cell, 0) + 1
    real = [k for k in cls if k not in ("decap_endcap", "physical_other")]
    resized = sum(1 for n, (cell, _) in cells.items() if n in synth_cells and synth_cells[n][0] != cell)
    synth_flops = sum(1 for c, _ in synth_cells.values() if FLOP.match(c))
    synth_latches = sum(1 for c, _ in synth_cells.values() if LATCH.match(c))
    cellstat = {
        "cells": sum(cls[k]["instances"] for k in real),
        "cell_area_um2": round(sum(cls[k]["area_um2"] for k in real), 4),
        "flip_flops": cls.get("flip_flops", {}).get("instances", 0), "latches": cls.get("latches", {}).get("instances", 0),
        "flow_inserted_cells": sum(cls.get(k, {}).get("instances", 0) for k in ("clock_buffers", "hold_buffers", "repair_buffers")),
        "clock_buffers": cls.get("clock_buffers", {}).get("instances", 0),
        "hold_buffers": cls.get("hold_buffers", {}).get("instances", 0),
        "repair_buffers": cls.get("repair_buffers", {}).get("instances", 0),
        "delay_cells_dlygate": sum(n for k in real for c, n in cls[k]["cell_types"].items() if "dlygate" in c or "dlymetal" in c),
        "resized_by_the_flow": resized,
        "synthesis": {"cells": len(synth_cells), "flip_flops": synth_flops, "latches": synth_latches,
                      "area_um2": round(sum(areas.get(c, 0.0) for c, _ in synth_cells.values()), 4),
                      "escaped_hierarchical_names": len(re.findall(r"\\\S*[./]\S*\s", open(synth).read()))},
        "physical_only": {k: cls[k]["instances"] for k in ("decap_endcap", "physical_other") if k in cls},
        "by_class": {k: {"instances": v["instances"], "area_um2": round(v["area_um2"], 4)} for k, v in sorted(cls.items())},
        "cell_types": {c: n for k in real for c, n in sorted(cls[k]["cell_types"].items())},
    }
    unknown = sorted({cell for _, (cell, _) in cells.items() if cell not in areas and not PHYS.match(cell)})
    if unknown:
        problems.append("cells without a liberty area: %s" % unknown[:5])

    # ---- simulations
    sims = {q: json.load(open(f"{out}/{q}.json")) for q in ("verify", "active", "idle")}
    ff1 = json.load(open(f"{out}/verify_ff1.json"))          # the verification from the complementary initial state
    if not ff1["valid"] or ff1.get("results_checked") != sims["verify"].get("results_checked"):
        problems.append("verify from the second initial state of the flip-flops: not valid: %s" % ff1["problems"])
    for q, s in sims.items():
        if not s["valid"] or s["sdf_errors"] or not s["sdf_annotated"]:
            problems.append(f"{q}: simulation not valid: {s['problems']}")
        if s.get("results_checked") != stim["sequences"][q]["results"] or s.get("records") != stim["sequences"][q]["records"]:
            problems.append(f"{q}: {s.get('results_checked')} results of {s.get('records')} records, the stimulus has "
                            f"{stim['sequences'][q]['results']} of {stim['sequences'][q]['records']}")
        rtl = json.load(open(f"{a.tbw}/rtlsim/{q}.json"))
        if (rtl.get("results_checked"), rtl.get("cycles"), rtl.get("window")) != (s.get("results_checked"), s.get("cycles"), s.get("window")):
            problems.append(f"{q}: the gate-level run differs from the RTL run (results, cycles or window)")
    wins = {}
    for q in ("active", "idle"):
        wins[q], p = window(out, q, f"{tb_top}/dut", cells, synth_cells, clock_ns, outs)
        problems += p
    act, idl = wins["active"], wins["idle"]
    M, T = act["operations"], act["cycles"]
    if M != stim["sequences"]["active"]["window_ops"] or M <= 0:
        problems.append(f"active: {M} operations in the window, the stimulus has {stim['sequences']['active']['window_ops']}")
    period_s = clock_ns * 1e-9
    pa, pi = act["power_W"], idl["power_W"]
    dyn_a, dyn_i = pa["internal"] + pa["switching"], pi["internal"] + pi["switching"]
    cap = float(resolved["OUTPUT_CAP_LOAD"]) * 1e-15
    leak_decap = act["classes_W"].get("decap_endcap", {}).get("leakage", 0.0)
    comb = act["groups_W"].get("combinational", {})
    comb_share = (comb.get("internal", 0) + comb.get("switching", 0)) / dyn_a if dyn_a else 0
    energy = {
        "operating_point": "tt_025C_1v80, clock %.0f ns" % clock_ns,
        "M_operations": M, "T_cycles": T, "cycles_per_op": T / M if M else None,
        "P_active_uW": {k: v * 1e6 for k, v in pa.items()},
        "E_dyn_per_op_pJ": dyn_a * T * period_s / M * 1e12 if M else None,
        "E_dyn_per_cycle_active_pJ": dyn_a * period_s * 1e12,
        "P_idle_dyn_uW": dyn_i * 1e6, "P_idle_uW": {k: v * 1e6 for k, v in pi.items()},
        "E_idle_dyn_per_cycle_pJ": dyn_i * period_s * 1e12,
        "E_dyn_per_op_above_idle_pJ": (dyn_a - dyn_i) * T * period_s / M * 1e12 if M else None,
        "P_leak_nW": pi["leakage"] * 1e9, "P_leak_active_window_nW": pa["leakage"] * 1e9,
        "P_leak_decap_endcaps_nW": leak_decap * 1e9, "P_leak_without_decaps_nW": (pi["leakage"] - leak_decap) * 1e9,
        "E_leak_per_op_pJ": pa["leakage"] * T * period_s / M * 1e12 if M else None,
        "combinational_share_of_dynamic_active": comb_share,
        "output_load_fF_of_the_sdc": cap * 1e15,
        "E_output_load_per_op_pJ": 0.5 * cap * VDD ** 2 * act["output_port_transitions"] / M * 1e12 if M else None,
        "output_port_transitions_per_op": act["output_port_transitions"] / M if M else None,
        "by_class_active_uW": {k: {"dynamic": (v["internal"] + v["switching"]) * 1e6, "leakage_nW": v["leakage"] * 1e9,
                                   "instances": v["instances"]} for k, v in sorted(act["classes_W"].items())},
        "by_class_idle_dyn_uW": {k: (v["internal"] + v["switching"]) * 1e6 for k, v in sorted(idl["classes_W"].items())},
    }
    if stim["protocol"] == "trace":
        energy["sets_in_window"] = act["sets"]
        energy["note"] = "operation = one decay update; the %d set cycles of the window are charged to the decays" % act["sets"]
    lat = sims["active"].get("latency")
    if lat:
        energy["latency_cycles_measured"] = {"min": lat["min"], "max": lat["max"], "mean": lat["sum"] / lat["operations"]}
    if comb_share < 0.02:
        problems.append("active: the combinational group is %.1f %% of the dynamic power" % (100 * comb_share))
    if pi["leakage"] <= 0:
        problems.append("no leakage power")
    if abs(pa["leakage"] - pi["leakage"]) > 0.25 * pi["leakage"]:
        problems.append("leakage differs by more than 25 %% between the windows (%.3e and %.3e W)" % (pa["leakage"], pi["leakage"]))
    tim = {c: timing(out, c) for c in ("tt_025C_1v80", "ss_100C_1v60")}
    for c, t in tim.items():
        if t["unclocked_register_pins"]:
            problems.append(f"{c}: {t['unclocked_register_pins']} unclocked register pins")
        if t["spef_unmatched"]:
            problems.append(f"{c}: {t['spef_unmatched']} unmatched SPEF entries in the timing run")
    gates = open(f"{out}/clock_gates.log").read().strip()
    measure = {"module": top, "protocol": stim["protocol"], "clock_ns": clock_ns, "cells": cellstat, "energy": energy,
               "timing": tim, "windows": wins, "simulations": sims,
               "verify_second_initial_state": {"valid": ff1["valid"], "results_checked": ff1.get("results_checked"),
                                               "sdf_errors": ff1["sdf_errors"]},
               "flip_flop_initial_values": open(f"{out}/ffinit.log").read().strip(),
               "stimulus": {k: stim[k] for k in ("seed", "golden_model_call", "model_sha256",
                                                 "model_sha256_of_the_rtl_generation", "vectors_reproduced_by_the_model",
                                                 "operands")},
               "sdf_sanitize": open(f"{out}/sdf_sanitize.log").read().strip(),
               "strip_phys_cells": open(f"{out}/strip_phys_cells.log").read().strip(),
               "clock_gates": gates, "power_script": "flow/tools/power_sta.tcl (unchanged): no external load on the ports",
               "gls_seconds": a.gls_seconds, "seconds": a.seconds, "problems": problems, "pass": not problems}
    json.dump(measure, open(f"{out}/measure.json", "w"), indent=1)
    print("measure: %s: %d cells (%.0f um2, %d flip-flops, %d inserted by the flow); E_dyn/op %.3f pJ over %.2f "
          "cycles/op (above idle %.3f pJ); idle dynamic %.3f uW; leakage %.2f nW; min period tt %.2f ns%s"
          % (top, cellstat["cells"], cellstat["cell_area_um2"], cellstat["flip_flops"], cellstat["flow_inserted_cells"],
             energy["E_dyn_per_op_pJ"] or 0, energy["cycles_per_op"] or 0, energy["E_dyn_per_op_above_idle_pJ"] or 0,
             energy["P_idle_dyn_uW"], energy["P_leak_nW"], tim["tt_025C_1v80"]["min_period_ns"],
             "" if not problems else "; PROBLEMS: " + "; ".join(problems[:4])))
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
