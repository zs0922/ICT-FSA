# Full normalization control+arithmetic diagnostic, never board acceptance.
if {$argc != 1} {error "expected fresh measurement directory"}
set out [file normalize [lindex $argv 0]]
set_param general.maxThreads 4
read_verilog -sv [file join $out NormalizeArithmetic.sv]
read_verilog -sv -define FSA_NORMALIZE_PRODUCT_PIPELINE [file join $out normalize.sv]
read_verilog -sv [file join $out wrapper.sv]
synth_design -mode out_of_context -top registered_normalize_control -part xcvu37p_CIV-fsvh2892-2L-e
create_clock -name control_clock -period 6.667 [get_ports clk]
# Only the wrapper's external pad paths are excluded. All internal register
# paths, including arithmetic-to-validation-to-output CE, remain timed.
set_false_path -from [get_ports {reset begin_valid value_dim[*] denominator[*] row_valid[*] in_valid numerator[*] in_index[*] out_ready}]
set_false_path -to [get_ports {begin_ready in_ready out_valid out_bits[*] out_index[*] done protocol_error busy}]
opt_design
place_design
route_design
report_timing_summary -max_paths 20 -file [file join $out timing.txt]
report_timing -delay_type max -max_paths 20 -input_pins -nets -file [file join $out setup.txt]
report_utilization -file [file join $out utilization.txt]
report_route_status -file [file join $out route.txt]
report_exceptions -file [file join $out exceptions.txt]
write_checkpoint [file join $out routed.dcp]
puts "MEASUREMENT COMPLETE: isolated normalization controller, not board timing"
exit
