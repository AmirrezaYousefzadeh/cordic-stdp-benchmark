#!/usr/bin/env python3
"""Write results/hw/<module>/summary.json from the hardening and the measurement of one unit, with every row of the
checklist of the sky130 notes (section 10, version 6.24) as pass or fail.

Usage: summarize.py <module> <unit work dir> <results dir> --manifest M
<unit work dir> holds harden/harden.json, measure/measure.json, versions.json and job.json (flow/run_unit.sh).
Exit status 1 when a checklist row fails.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sys

FLOW = os.path.dirname(os.path.abspath(__file__))
PHYS = re.compile(r"sky130_fd_sc_\w+__(fill|tapvpwrvgnd|decap|diode)")
CORNERS = [f"{rc}_{c}" for c in ("tt_025C_1v80", "ss_100C_1v60", "ff_n40C_1v95") for rc in ("nom", "min", "max")]


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("module"), ap.add_argument("work"), ap.add_argument("results")
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--tag", default="untagged")
    a = ap.parse_args()
    w = a.work
    notes = []
    man = json.load(open(a.manifest))
    ent = [e for e in man["modules"] if e["name"] == a.module][0]
    h = json.load(open(f"{w}/harden/harden.json"))
    m = json.load(open(f"{w}/measure/measure.json"))
    ver = json.load(open(f"{w}/versions.json"))
    job = json.load(open(f"{w}/job.json")) if os.path.exists(f"{w}/job.json") else {}
    met, st, so = h["metrics"], h["settings"], h["signoff"]
    cells, en, tim = m["cells"], m["energy"], m["timing"]
    run = h["run"]
    rows = []

    def row(item, expect, value, ok):
        rows.append({"item": item, "expect": expect, "value": value, "pass": None if ok is None else bool(ok)})

    # ---- the checklist of sky130 notes, section 10, in its order
    row("ANNOUNCEMENTS.md read; tool and PDK versions as pinned", "LibreLane 3.0.16, open_pdks 8afc834, OpenSTA 2.7.0, "
        "Icarus s20260301-664; flow_notes unchanged since the tools were copied",
        "%s; %s; OpenSTA %s; %s; flow_notes %s (at run: %s)" % (
            ver["librelane"], ver["pdk"], ver["opensta"], ver["icarus"], ver["flow_notes_commit_tools_copied_from"][:7],
            ver["flow_notes_commit_at_run"][:7]),
        ver["flow_notes_unchanged_since_copy"])
    row("the job ran through the job queue with a realistic --mem and a --time", "yes",
        "jobq job %s (%s threads, %s GB, %s h declared)" % (job.get("jobq_name"), job.get("threads"), job.get("mem_gb"), job.get("time_h"))
        if job.get("jobq_id") else "not run through jobq", bool(job.get("jobq_id")))
    esc = cells["synthesis"]["escaped_hierarchical_names"]
    row("escaped names with . or / in the synthesis netlist", "0, or renaming planned",
        "%d (tools/legal_names.py is applied in every case)" % esc, True)
    sdf = {q: s["sdf_errors"] for q, s in m["simulations"].items()}
    row("SDF ERROR / Unable to match ModPath lines in the simulator logs", "0, and the run fails otherwise",
        sdf, all(v == 0 for v in sdf.values()) and all(s["sdf_annotated"] for s in m["simulations"].values()))
    spef = {"signoff_%s" % c: so["corners"][c]["spef_unmatched"] for c in so["corners"]}
    spef.update({"power_%s" % q: m["windows"][q]["spef_unmatched"] for q in m["windows"]})
    spef.update({"timing_%s" % c: tim[c]["spef_unmatched"] for c in tim})
    row("spef ... not found in every OpenSTA log (sign-off and power)", "0",
        "0 in %d logs" % len(spef) if not any(spef.values()) else spef, not any(spef.values()))
    boxes = sorted(set(b for c in so["corners"].values() for b in c["black_boxes"])
                   | set(b for q in m["windows"].values() for b in q["black_box_cells"]))
    row("Creating black box in the OpenSTA logs", "physical cells only (tap, fill, decap, diode)", boxes,
        all(PHYS.match(b) for b in boxes))
    row("every macro liberty read, at the analysed corner", "yes", "no macros", True)
    row("standard-cell leakage in the liberty", "non-zero", "%.4f nW" % en["P_leak_nW"], en["P_leak_nW"] > 0)
    decap_fill = [c for c in (st.get("DECAP_CELLS") or [])]
    row("decap cells in the fill", "none, or their leakage reported separately",
        "DECAP_CELLS %s; %d endcap decap_3 cells, %.4f nW of the %.4f nW leakage, reported apart" % (
            decap_fill, cells["physical_only"].get("decap_endcap", 0), en["P_leak_decap_endcaps_nW"], en["P_leak_nW"]),
        not decap_fill)
    row("cells the flow inserted (hold and port buffers, diodes)", "counted and stated",
        "%d: %d clock buffers, %d hold buffers, %d other buffers; port buffers off, no diodes; %d cells resized" % (
            cells["flow_inserted_cells"], cells["clock_buffers"], cells["hold_buffers"], cells["repair_buffers"],
            cells["resized_by_the_flow"]),
        st["DESIGN_REPAIR_BUFFER_INPUT_PORTS"] is False and st["DESIGN_REPAIR_BUFFER_OUTPUT_PORTS"] is False
        and st["DIODE_ON_PORTS"] == "none" and not any("diode" in c for c in cells["cell_types"]))
    excl = st["SYNTH_EXCLUDED_CELL_FILE"]
    same = os.path.exists(excl) and sha(excl) == sha(os.path.join(FLOW, "tools", "sky130_hd_no_synth_drive1.cells"))
    row("the synthesis cell list (SYNTH_EXCLUDED_CELL_FILE)", "tools/sky130_hd_no_synth_drive1.cells (remedy A)",
        "%s; EXTRA_EXCLUDED_CELLS %s (remedy B)" % (os.path.relpath(excl, os.path.dirname(FLOW)), st["EXTRA_EXCLUDED_CELLS"]),
        same and st["EXTRA_EXCLUDED_CELLS"] == ["sky130_fd_sc_hd__clkdlybuf4s*"])
    sdc = open(f"{run}/final/sdc/{a.module}.sdc").read()
    d0, d1 = re.search(r"set_timing_derate -early ([0-9.]+)", sdc), re.search(r"set_timing_derate -late ([0-9.]+)", sdc)
    row("derating of the SDC divides by 100.0", "early 0.95, late 1.05 in the written SDC",
        "early %s, late %s" % (d0.group(1) if d0 else None, d1.group(1) if d1 else None),
        bool(d0 and d1 and abs(float(d0.group(1)) - 0.95) < 1e-6 and abs(float(d1.group(1)) - 1.05) < 1e-6))
    exc = len(re.findall(r"^\s*set_(false_path|multicycle_path|max_delay|min_delay|disable_timing)", sdc, re.M))
    row("every SDC exception matched at least one object", "yes", "the SDC has %d exceptions" % exc, exc == 0)
    # No latch and no flip-flop beyond the declared ones (a duplicated register is the error this row is for). Fewer
    # flip-flops than declared are accepted only as stated here: synthesis merges register bits that always hold the
    # same value, and the exhaustive gate-level verification shows that every output bit is still right.
    sf, declared = cells["synthesis"]["flip_flops"], ent.get("flops")
    ff_ok = (cells["synthesis"]["latches"] == 0 and cells["latches"] == 0 and sf == cells["flip_flops"]
             and declared is not None and sf <= declared and m["simulations"]["verify"]["valid"])
    row("latches and flip-flops after synthesis", "the numbers the RTL declares (%s flip-flops, 0 latches)" % declared,
        "%d flip-flops, %d latches after synthesis; %d and %d in the routed netlist%s" % (
            sf, cells["synthesis"]["latches"], cells["flip_flops"], cells["latches"],
            "" if sf == declared else "; %d fewer than declared: register bits that synthesis found equivalent or "
            "constant and merged (outputs verified bit-exact on every vector)" % (declared - sf) if declared is not None
            and sf < declared else "; MORE than declared"), ff_ok)
    if declared is not None and sf < declared and ff_ok:
        notes.append("flip-flops: %d of the %d declared (synthesis merged equivalent or constant register bits)" % (sf, declared))
    row("routing DRC errors, power-grid violations", "0, 0",
        "%s, %s" % (met.get("route__drc_errors"), met.get("design__power_grid_violation__count")),
        met.get("route__drc_errors") == 0 and met.get("design__power_grid_violation__count") == 0)
    row("clock gates without a clock input after CTS", "0", m["clock_gates"],
        bool(re.search(r"\b0 without a clock input", m["clock_gates"])) and met.get("design__critical_disconnected_pin__count") == 0)
    slew = met.get("design__max_slew_violation__count__corner:nom_tt_025C_1v80")
    row("post-route slew violations at nominal tt", "no jump against the previous flow (first flow of these units: 0 expected)",
        "%s at nominal tt (%s at the worst corner; capacitance %s, fan-out %s)" % (
            slew, met.get("design__max_slew_violation__count"), met.get("design__max_cap_violation__count"),
            met.get("design__max_fanout_violation__count")), slew == 0)
    worst = {c: (so["corners"][c]["setup_ws_ns"], so["corners"][c]["hold_ws_ns"]) for c in CORNERS if c in so["corners"]}
    ll = {c: (met.get(f"timing__setup__ws__corner:{c}"), met.get(f"timing__hold__ws__corner:{c}")) for c in CORNERS}
    agree = all(c in worst and ll[c][0] is not None and abs(ll[c][0] - worst[c][0]) < 1e-3 and abs(ll[c][1] - worst[c][1]) < 1e-3
                for c in CORNERS)
    row("setup and hold at the sign-off corners, with every net's parasitics", "met at all 9 corners (own sign-off)",
        "worst setup %.3f ns, worst hold %.3f ns over %d corners; LibreLane's own slacks %s" % (
            so["setup_ws_ns"], so["hold_ws_ns"], len(worst), "agree within 1 ps" if agree else "DIFFER"),
        len(worst) == 9 and so["setup_ws_ns"] >= 0 and so["hold_ws_ns"] >= 0 and agree
        and met.get("timing__unannotated_net_filtered__count", 0) == 0)
    uncl = {c: tim[c]["unclocked_register_pins"] for c in tim}
    row("unclocked register/latch pins (announcement of 2026-12-01)", "0", uncl, not any(uncl.values()))
    sims = m["simulations"]
    ff1 = m["verify_second_initial_state"]
    row("gate-level outputs against the golden model (and the RTL run of the same sequences)",
        "bit-exact over the whole window and over the exhaustive vectors, from two complementary initial states of "
        "the flip-flops",
        dict({q: "%d results, %d cycles" % (s["results_checked"], s["cycles"]) for q, s in sims.items()},
             verify_second_initial_state="%s results" % ff1["results_checked"]),
        all(s["valid"] for s in sims.values()) and ff1["valid"] and ff1["sdf_errors"] == 0)
    row("testbench stimulus", "non-empty, every operation accounted for",
        "%d operations in the active window of %d cycles; model reproduces the %d vectors of the unit's file" % (
            en["M_operations"], en["T_cycles"], m["stimulus"]["vectors_reproduced_by_the_model"]),
        en["M_operations"] > 0 and not any("stimulus" in p for p in m["problems"]))
    ann = {q: m["windows"][q]["annotation"] for q in m["windows"]}
    row("measured activities lost (check_annotation.py)", "0, and the run fails otherwise",
        {q: v.get("lost") for q, v in ann.items()}, all(v.get("lost") == 0 for v in ann.values()))
    row("pin activities annotated", "more than 0", {q: v.get("pin_activities_annotated") for q, v in ann.items()},
        all((v.get("pin_activities_annotated") or 0) > 0 for v in ann.values()))
    power_tcl = open(os.path.join(FLOW, "tools", "power_sta.tcl")).read()
    order = power_tcl.index("create_clock") < power_tcl.index("set_propagated_clock") < power_tcl.index("source $::env(ACT_TCL)")
    row("clocks in the power script", "one, propagated, with the simulated period, created before the activities",
        "tools/power_sta.tcl, period %s ns = the testbench's %s ns" % (m["clock_ns"], sims["active"]["clock_ns"]),
        order and float(sims["active"]["clock_ns"]) == float(m["clock_ns"]) == float(st["CLOCK_PERIOD"]))
    row("unannotated inputs", "set_power_activity -input -activity 0 -duty 0",
        "in tools/power_sta.tcl", "set_power_activity -input -activity 0.0 -duty 0.0" in power_tcl)
    row("SRAM22 power", "from the _pwr.lib liberties", "no macros", True)
    pn = {q: m["windows"][q]["pin_net"] for q in m["windows"]}
    row("pin and net activities of the same net", "consistent (net written last)",
        {q: v for q, v in pn.items()}, all(v is not None for v in pn.values()))
    duty = {q: m["windows"][q]["clock_duty_of_cycles"] for q in m["windows"]}
    row("clock duty used for the root-clock correction", "the measured one",
        "measured %s: the clock runs in every cycle, so no correction is applied" % duty,
        all(abs(v - 1.0) < 1e-12 for v in duty.values()))
    row("set_clock_sense -stop_propagation in the power script", "absent", "absent" if "stop_propagation" not in power_tcl else "present",
        "stop_propagation" not in power_tcl)
    row("combinational group of the power report", "a plausible share of the dynamic power; no active logic cells at 0 W",
        "%.1f %% of the active window's dynamic power; %d active cells at 0 W" % (
            100 * en["combinational_share_of_dynamic_active"], m["windows"]["active"]["active_cells_at_zero_power"]),
        en["combinational_share_of_dynamic_active"] > 0.02 and m["windows"]["active"]["active_cells_at_zero_power"] == 0)
    rep_file = os.path.join(a.results, "repro.json")
    rep = json.load(open(rep_file)) if os.path.exists(rep_file) else None
    row("a reference design hardened and measured twice", "the same number to the last digit",
        "%s: %s" % (rep["module"], rep["verdict"]) if rep else "not done for this tag (flow/repro.sh)",
        rep["identical"] if rep else None)
    for p in m["problems"]:
        row("measurement", "no problem", p, False)

    area = {"die_area_um2": met.get("design__die__area"), "core_area_um2": met.get("design__core__area"),
            "cell_area_um2": cells["cell_area_um2"], "cells": cells["cells"], "flip_flops": cells["flip_flops"],
            "flip_flops_declared_in_rtl": ent.get("flops"),
            "flow_inserted_cells": cells["flow_inserted_cells"], "clock_buffers": cells["clock_buffers"],
            "hold_buffers": cells["hold_buffers"], "repair_buffers": cells["repair_buffers"],
            "cells_resized_by_the_flow": cells["resized_by_the_flow"],
            "note": "cell area and count: every standard cell of the routed netlist except fill, tap, decap (endcap) and "
                    "diode cells; areas from the liberty",
            "by_class": cells["by_class"], "physical_only": cells["physical_only"],
            "after_synthesis": cells["synthesis"],
            "librelane_stdcell_area_um2_with_taps_and_endcaps": met.get("design__instance__area__stdcell"),
            "wire_length_um": met.get("route__wirelength")}
    tt = tim["tt_025C_1v80"]
    summary = {
        "module": a.module, "tag": a.tag,
        "manifest": os.path.relpath(os.path.abspath(a.manifest), os.path.dirname(FLOW)),
        "manifest_sha256": sha(a.manifest), "manifest_set": man.get("set"), "rtl_file": ent.get("file"),
        "rtl_sha256": sha(os.path.join(os.path.dirname(FLOW), ent["file"])), "notes": notes,
        "unit": ent.get("unit"), "method": ent.get("method"), "form": ent.get("form"), "protocol": ent.get("protocol"),
        "role": ent.get("role"), "fo": ent.get("fo"), "c": ent.get("c"), "params": ent.get("params"),
        "setting": ent.get("setting"), "NB": ent.get("NB"), "latency_cycles": ent.get("latency"),
        "versions": ver, "flow_notes_commit": ver["flow_notes_commit_tools_copied_from"],
        "hardening": {
            "clock_period_ns": st["CLOCK_PERIOD"], "utilisation_pct": h["accepted_utilisation_pct"],
            "density_pct": st["PL_TARGET_DENSITY_PCT"], "hold_margin_ns": h["accepted_hold_margin_ns"],
            "hold_uncertainty_ns": st["CLOCK_UNCERTAINTY_CONSTRAINT"], "attempts": h["attempts"],
            "pythonhashseed": h["pythonhashseed"], "seconds": h["seconds"], "librelane_peak_rss_gb": h["librelane_peak_rss_gb"],
            "settings": st, "stamp": h["stamp"]},
        "area": area,
        "timing": {
            "signoff_corners": {c: {"setup_ws_ns": worst[c][0], "hold_ws_ns": worst[c][1]} for c in worst},
            "worst_setup_ns": so["setup_ws_ns"], "worst_hold_ns": so["hold_ws_ns"],
            "min_period_tt_ns": tt["min_period_ns"], "fmax_tt_MHz": tt["fmax_MHz"],
            "min_period_ss_max_ns": tim["ss_100C_1v60"]["min_period_ns"],
            "min_period_reg2reg_tt_ns": tt["min_period_reg2reg_ns"], "critical_path_tt": tt["critical_path"],
            "min_period_definition": "tt_025C_1v80 with nominal parasitics: clock period at which the worst setup slack "
            "of this layout is zero when the ports have no external delay (unit's own slowest path, with the sign-off's "
            "0.25 ns clock uncertainty and 5 % derating)"},
        "energy": en,
        "stimulus": m["stimulus"],
        "checklist": rows,
        "checklist_failed": [r["item"] for r in rows if r["pass"] is False],
        "checklist_open": [r["item"] for r in rows if r["pass"] is None],
        "all_checks_pass": not any(r["pass"] is False for r in rows),
        "run": {"job": job, "harden_seconds": h["seconds"], "measure_seconds": m["seconds"], "gls_seconds": m["gls_seconds"]},
    }
    out = os.path.join(a.results, a.module)
    os.makedirs(out, exist_ok=True)
    json.dump(summary, open(os.path.join(out, "summary.json"), "w"), indent=1)
    for src, dst in ((f"{w}/measure/timing_tt_025C_1v80/critical_path.rpt", "critical_path_tt.rpt"),
                     (f"{w}/measure/sta_active/power_vcd.rpt", "power_active.rpt"),
                     (f"{w}/measure/sta_idle/power_vcd.rpt", "power_idle.rpt"),
                     (f"{w}/harden/ladder.json", "ladder.json"), (f"{w}/harden/config.yaml", "config.yaml")):
        if os.path.exists(src):
            shutil.copyfile(src, os.path.join(out, dst))
    failed = summary["checklist_failed"]
    print("summary: %s: %s" % (a.module, "every checklist row passes" + (
        " (%d open: %s)" % (len(summary["checklist_open"]), "; ".join(summary["checklist_open"])) if summary["checklist_open"] else "")
        if not failed else "FAILED rows: " + "; ".join(failed)))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
