# Timing facts of a routed unit at one corner, beyond the slacks of the sign-off (flow/signoff_unit.sh); run inside
# the LibreLane environment (OpenSTA 2.7.0). Environment: LIB_SC (liberties of the corner), NETLIST, SPEF, SDC (the
# run's written SDC), TOP, RPT (a directory for the reports), OUT (a JSON file), optionally CLK_PORT (default clk).
#  1. check_setup -verbose: unclocked registers pass every slack check (sky130 notes 6.2), so their count must be 0;
#     also unconstrained endpoints, ports without a delay, loops.
#  2. The minimum clock period of this layout at this corner:
#     - min_period_ns: the period at which the worst setup slack becomes zero when the ports have no external delay
#       (set_input_delay 0, set_output_delay 0): the unit's own slowest path, register to register, input to
#       register or register to output, with the sign-off's clock uncertainty and derating and the SDC's driving
#       cell and output load. With the SDC's own port delays (20 % of the period each way) the limit would mix the
#       unit with an assumption about its neighbours.
#     - min_period_reg2reg_ns: OpenSTA's report_clock_min_period (paths between registers only; 0 when there is none).
#     Slack commands return seconds (sky130 notes 6.2).
foreach l $::env(LIB_SC) { read_liberty $l }
read_verilog $::env(NETLIST)
link_design $::env(TOP)
read_spef $::env(SPEF)
read_sdc $::env(SDC)
set_propagated_clock [all_clocks]
set rpt $::env(RPT)
file mkdir $rpt
set clkport [expr {[info exists ::env(CLK_PORT)] ? $::env(CLK_PORT) : "clk"}]
if { [llength [all_clocks]] != 1 } { puts "unit_timing: expected one clock, found [llength [all_clocks]]"; exit 1 }
set clk [lindex [all_clocks] 0]
set period [get_property $clk period]

check_setup -verbose > $rpt/check_setup.rpt
set ws_sdc [expr {[sta::worst_slack_cmd max] * 1e9}]
set hs_sdc [expr {[sta::worst_slack_cmd min] * 1e9}]
report_clock_min_period > $rpt/clock_min_period.rpt
report_checks -path_delay max -group_count 1 -fields {slew cap input_pins} -digits 3 > $rpt/critical_path_sdc.rpt

# the unit's own paths: no external delay at the ports
set ins {}
foreach p [all_inputs] { if { [get_full_name $p] ne $clkport } { lappend ins $p } }
if { [llength $ins] } { set_input_delay 0 -clock $clk $ins }
set_output_delay 0 -clock $clk [all_outputs]
set ws0 [expr {[sta::worst_slack_cmd max] * 1e9}]
report_checks -path_delay max -group_count 1 -fields {slew cap input_pins} -digits 3 > $rpt/critical_path.rpt
report_checks -path_delay max -group_count 1 -format full_clock_expanded -digits 3 > $rpt/critical_path_clock.rpt

set f [open $::env(OUT) w]
puts $f "{\"clock_period_ns\": $period, \"setup_ws_sdc_ns\": $ws_sdc, \"hold_ws_sdc_ns\": $hs_sdc, \"setup_ws_no_port_delay_ns\": $ws0, \"min_period_ns\": [expr {$period - $ws0}]}"
close $f
puts "UNIT_TIMING period $period ws_sdc $ws_sdc ws_no_port_delay $ws0 min_period [expr {$period - $ws0}]"
exit 0
