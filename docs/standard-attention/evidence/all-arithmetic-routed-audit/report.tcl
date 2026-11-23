# Read-only reporting of an existing checkpoint. No constraint changes, design
# optimization, checkpoint writes, bitstream export or device access.
if {$argc != 2} {error "Usage: report_routed_checkpoint.tcl DCP NEW_REPORT_DIRECTORY"}
lassign $argv dcp out
set dcp [file normalize $dcp]
set out [file normalize $out]
if {![file isfile $dcp]} {error "Missing checkpoint: $dcp"}
if {[file exists $out]} {error "Refusing to overwrite existing reports: $out"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
# Always retain route/DRC/clocks, even when timing or expected clocks fail.
report_route_status -file $out/route_status.txt
report_drc -file $out/drc.txt
report_clocks -file $out/clocks.txt
report_utilization -hierarchical -file $out/utilization.txt
report_utilization -slr -file $out/utilization_slr.txt
report_timing_summary -max_paths 20 -file $out/timing.txt
report_clock_interaction -file $out/clock_interaction.txt
report_cdc -details -file $out/cdc.txt
check_timing -verbose -file $out/check_timing.txt
report_exceptions -file $out/exceptions.txt
foreach kind {max min} {
 report_timing -delay_type $kind -max_paths 100 -input_pins -nets -file $out/global_${kind}_top100.txt
}
set dut [get_clocks -quiet clk_out1_harnessSysPLL]
set apb [get_clocks -quiet clk_out2_harnessSysPLL]
set valid 0
if {[llength $dut] == 1 && [llength $apb] == 1} {
 set valid [expr {abs([get_property PERIOD $dut]-1000.0/150.0)<0.001 && abs([get_property PERIOD $apb]-10.0)<0.001}]
}
set f [open $out/report-status.txt w]
puts $f "checkpoint=$dcp"
puts $f "expected_clocks_present=$valid"
puts $f "release_approved=false"
puts $f "Reports alone do not establish route, DRC, timing or CDC acceptance."
close $f
close_design
if {!$valid} {
 error "Expected 150MHz DUT / 100MHz APB clocks absent. Reports retained; do not treat unconstrained paths as passing. Diagnose original constraints; this script does not add or relax them."
}
puts "REPORTS COMPLETE: inspect route/DRC/constraints/CDC and run check_physical_timing.py; no image approved or exported"
exit
