# Read-only endpoint evidence. Does not waive constraints or mutate the design.
if {$argc != 2} {error "Usage: inspect_hbm_constraints.tcl DCP NEW_OUTPUT_DIR"}
lassign $argv dcp out
if {![file isfile $dcp] || [file exists $out]} {error "Missing DCP or existing output"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
set f [open $out/endpoints.txt w]
puts $f "checkpoint=[file normalize $dcp]"
puts $f "diagnostic_only=true"
set count 0
foreach index {0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15} {
 set base "dutDomain/ram_hbm/inst/ONE_STACK.u_hbm_top/ONE_STACK_HBM.hbm_one_stack_intf/HBM_SNGLBLI_INTF_AXI<${index}>_INST"
 set cell [get_cells -quiet $base]
 if {[llength $cell] != 1} {error "Missing HBM interface $index"}
 set targets [get_pins -of_objects $cell -filter {REF_PIN_NAME == BREADY || REF_PIN_NAME == RREADY || REF_PIN_NAME =~ *CLK* || REF_PIN_NAME =~ *RESET*}]
 foreach pin $targets {
  puts $f "PIN $pin"
  puts $f "  CLOCKS [get_clocks -quiet -of_objects $pin]"
  # -leaf crosses hierarchical boundaries without enumerating all constant-net
  # aliases and their loads. Only source pins, not the whole shared GND net.
  set nets [get_nets -quiet -of_objects $pin]
  foreach driver [get_pins -quiet -leaf -of_objects $nets -filter {DIRECTION == OUT}] {
   puts $f "  DRIVER $driver REF=[get_property REF_NAME [get_cells -of_objects $driver]]"
  }
  if {$index > 0 && [get_property REF_PIN_NAME $pin] in {BREADY RREADY}} {incr count}
 }
}
if {$count != 30} {error "Expected 30 inactive-channel READY endpoints, found $count"}
set prst [get_ports -quiet prst_n]
if {[llength $prst] != 1} {error "Missing prst_n"}
puts $f "PORT prst_n ENDPOINTS"
foreach endpoint [all_fanout -flat -endpoints_only -from $prst] {puts $f "  $endpoint"}
close $f
report_exceptions -file $out/exceptions.txt
check_timing -verbose -file $out/check_timing.txt
close_design
puts "INSPECTION COMPLETE: no waiver or physical acceptance"
exit
