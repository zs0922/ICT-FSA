# Fresh vendor IP and full implementation; no bitstream or board programming.
set scriptdir [file join $::env(FSA_STANDARD_IMPL) shell xilinx common tcl]
set_param general.maxThreads 4
source [file join $scriptdir prologue.tcl]
source [file join $scriptdir init.tcl]
source [file join $scriptdir synth.tcl]
file mkdir [file join $wrkdir audit]
# Preserve vendor post_synth before applying the independently diagnosed fix.
source [file join $::env(FSA_STANDARD_IMPL) annotate_reset_chain.tcl]
write_checkpoint [file join $wrkdir post_synth_reset_attributes.dcp]
report_utilization -hierarchical -file [file join $wrkdir audit post_synth_utilization.txt]
report_timing_summary -max_paths 20 -file [file join $wrkdir audit post_synth_timing.txt]
source [file join $scriptdir opt.tcl]
source [file join $scriptdir place.tcl]
source [file join $scriptdir route.tcl]
report_route_status -file [file join $wrkdir audit route_status.txt]
report_drc -file [file join $wrkdir audit drc.txt]
report_utilization -hierarchical -file [file join $wrkdir audit utilization.txt]
report_utilization -slr -file [file join $wrkdir audit utilization_slr.txt]
report_timing_summary -max_paths 20 -file [file join $wrkdir audit timing.txt]
report_clocks -file [file join $wrkdir audit clocks.txt]
report_clock_interaction -file [file join $wrkdir audit clock_interaction.txt]
report_cdc -details -file [file join $wrkdir audit cdc.txt]
report_bus_skew -file [file join $wrkdir audit bus_skew.txt]
check_timing -verbose -file [file join $wrkdir audit check_timing.txt]
report_exceptions -file [file join $wrkdir audit exceptions.txt]
foreach kind {max min} {
 report_timing -delay_type $kind -max_paths 100 -input_pins -nets -file [file join $wrkdir audit global_${kind}_top100.txt]
}
set dut [get_clocks clk_out1_harnessSysPLL]
set apb [get_clocks clk_out2_harnessSysPLL]
if {[llength $dut]!=1 || [llength $apb]!=1} {error "Missing expected clock"}
if {abs([get_property PERIOD $dut]-1000.0/150)>0.001 || abs([get_property PERIOD $apb]-10)>0.001} {error "Unexpected DUT/APB period"}
foreach kind {max min} {
 set paths [get_timing_paths -delay_type $kind -max_paths 1]
 if {[llength $paths]!=1 || [get_property SLACK $paths]<0} {error "Global $kind timing failed; reports retained"}
}
puts "PASS: routed timing max/min nonnegative; CDC/constraints still require review; no bitstream exported"
exit
