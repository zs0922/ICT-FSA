set_param general.maxThreads 4
open_checkpoint /tmp/fsa-nm37-standard-implementation.G3vGhc/design/obj/post_place.dcp
report_clocks -file /tmp/fsa-ftz-postplace-diagnosis01/clocks.txt
report_timing_summary -max_paths 20 -file /tmp/fsa-ftz-postplace-diagnosis01/timing.txt
report_timing -delay_type max -max_paths 30 -input_pins -nets -file /tmp/fsa-ftz-postplace-diagnosis01/setup_top30.txt
puts "DIAGNOSTIC ONLY: post-placement estimate, no constraints changed, no image approved"
close_design
exit
