# Registered isolated normalization diagnostic; not board timing acceptance.
if {$argc != 1} {error "expected fresh measurement directory"}
set out [file normalize [lindex $argv 0]]
set_param general.maxThreads 4
read_verilog -sv [file join $out NormalizeArithmetic.sv]
read_verilog -sv [file join $out wrapper.sv]
synth_design -mode out_of_context -top registered_normalize -part xcvu37p_CIV-fsvh2892-2L-e
create_clock -name arithmetic_clock -period 6.667 [get_ports clk]
set_false_path -from [get_ports {enable denominator[*] numerator[*] factors[*]}]
set_false_path -to [get_ports {valid_out reciprocal_out[*] products_out[*]}]
opt_design
place_design
route_design
report_timing_summary -max_paths 10 -file [file join $out timing.txt]
report_timing -delay_type max -max_paths 10 -input_pins -file [file join $out setup.txt]
report_utilization -file [file join $out utilization.txt]
report_route_status -file [file join $out route.txt]
write_checkpoint [file join $out routed.dcp]
puts "MEASUREMENT COMPLETE: isolated registered arithmetic only, no board acceptance"
exit
