# Out-of-context synthesis of ONE unit on a 7-series FPGA part (Vivado), in a fresh Vivado process.
#   vivado -mode batch -nojournal -nolog -source fpga/synth_one.tcl -tclargs <top> <verilog file> <out dir> <part> <mode>
# <mode>: logic = -max_dsp 0 -max_bram 0 (everything in LUTs, flip-flops and carry chains);
#         hard  = Vivado's defaults (DSP blocks and block RAM where the tool infers them).
# Writes <out>/<top>.<mode>.util.rpt (report_utilization), <out>/<top>.<mode>.cells (leaf cells per primitive type)
# and <out>/<top>.<mode>.funcsim.v (functional netlist of Xilinx primitives, for the simulation of fpga/verify_fpga.py).
# One process per unit and mode: an earlier batch that synthesized every unit in one Vivado session gave netlists
# with registers or logic missing (results/fpga/old_session/), so no state may carry over between units.
lassign $argv name file outdir part mode
file mkdir $outdir
set_param general.maxThreads 2
create_project -in_memory -part $part
read_verilog $file
if {$mode eq "logic"} {
    synth_design -top $name -part $part -mode out_of_context -max_dsp 0 -max_bram 0
} elseif {$mode eq "hard"} {
    synth_design -top $name -part $part -mode out_of_context
} else {
    error "unknown mode $mode"
}
report_utilization -file "$outdir/$name.$mode.util.rpt"
write_verilog -mode funcsim -force "$outdir/$name.$mode.funcsim.v"
array unset hist
foreach c [get_cells -hierarchical -filter {IS_PRIMITIVE}] {
    set r [get_property REF_NAME $c]
    if {[info exists hist($r)]} { incr hist($r) } else { set hist($r) 1 }
}
set fo [open "$outdir/$name.$mode.cells.tmp" w]
foreach r [lsort [array names hist]] { puts $fo "$r $hist($r)" }
close $fo
file rename -force "$outdir/$name.$mode.cells.tmp" "$outdir/$name.$mode.cells"
puts "synth_one: $name $mode done"
