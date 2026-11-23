# Read-only report of explicit CDC bus-skew constraints on a routed checkpoint.
if {$argc != 2} {error "Usage: inspect_bus_skew.tcl DCP NEW_OUTPUT_DIR"}
lassign $argv dcp out
if {![file isfile $dcp] || [file exists $out]} {error "Need existing DCP and new output directory"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
report_bus_skew -file [file join $out bus_skew.txt]
close_design
puts "BUS SKEW REPORT COMPLETE: inspect report, no design or constraint changes"
exit
