# SUPERSEDED (2026-12-06): do not use. Synthesizing many designs in one Vivado session gave netlists with registers
# or logic missing for some designs (reports kept in results/fpga/old_session/). Use fpga/run_fpga.sh, which runs
# fpga/synth_one.tcl in a fresh Vivado process per design and checks every netlist by simulation.
# Out-of-context synthesis of the arithmetic units on a 7-series FPGA part (Vivado), one unit after the other.
#   vivado -mode batch -nojournal -nolog -source fpga/synth_units.tcl -tclargs <unit list> <out dir> <part>
# <unit list>: one line per unit, "<top module> <verilog file>". Every unit is synthesized twice:
#   logic  -max_dsp 0 -max_bram 0 : everything in LUTs and flip-flops (tables as logic, multipliers in LUTs and carry
#                                   chains); the like-for-like logic cost
#   hard   Vivado's defaults      : DSP blocks and block RAM allowed where the tool infers them
# Written per unit and mode: <out>/<top>.<mode>.util.rpt (report_utilization) and <out>/<top>.<mode>.cells (the
# number of leaf cells per primitive type, one "REF_NAME count" per line). A unit whose .cells file exists is skipped,
# so the run can be repeated. No clock constraint is needed for a resource count; timing is not reported.
set listfile [lindex $argv 0]
set outdir   [lindex $argv 1]
set part     [lindex $argv 2]
file mkdir $outdir
set_param general.maxThreads 2
set fh [open $listfile r]
set units [split [string trim [read $fh]] "\n"]
close $fh
foreach line $units {
    set name [lindex $line 0]
    set file [lindex $line 1]
    foreach mode {logic hard} {
        set done "$outdir/$name.$mode.cells"
        if {[file exists $done]} { continue }
        puts "==== $name ($mode)"
        if {[catch {
            create_project -in_memory -part $part
            read_verilog $file
            if {$mode eq "logic"} {
                synth_design -top $name -part $part -mode out_of_context -max_dsp 0 -max_bram 0
            } else {
                synth_design -top $name -part $part -mode out_of_context
            }
            report_utilization -file "$outdir/$name.$mode.util.rpt"
            array unset hist
            foreach c [get_cells -hierarchical -filter {IS_PRIMITIVE}] {
                set r [get_property REF_NAME $c]
                if {[info exists hist($r)]} { incr hist($r) } else { set hist($r) 1 }
            }
            set fo [open "$done.tmp" w]
            foreach r [lsort [array names hist]] { puts $fo "$r $hist($r)" }
            close $fo
            file rename -force "$done.tmp" $done
            close_project
        } msg]} {
            puts "FAILED $name ($mode): $msg"
            catch {close_project}
        }
    }
}
puts "synth_units: done"
