set_param general.maxThreads 4
set out /tmp/fsa-pv-bank-swap-postplace-review01
if {[file exists $out]} {error "Refusing existing output"}
file mkdir $out
open_checkpoint /tmp/fsa-nm37-standard-implementation.PFSulk/design/obj/post_place.dcp
report_timing_summary -max_paths 10 -file $out/timing.txt
report_timing -delay_type max -max_paths 20 -input_pins -nets -file $out/setup_top20.txt
report_utilization -hierarchical -file $out/utilization.txt
report_utilization -slr -file $out/utilization_slr.txt
report_design_analysis -congestion -file $out/congestion.txt
close_design
puts "REPORTS COMPLETE: post-place diagnosis only; no checkpoint changed"
exit
