# Read-only inspection of actual routed PCIe vendor CDC structures.
if {$argc != 2} {error "Usage: inspect_vendor_cdc.tcl DCP NEW_OUTPUT_DIR"}
lassign $argv dcp out
set dcp [file normalize $dcp]
set out [file normalize $out]
if {![file isfile $dcp] || [file exists $out]} {error "Need existing DCP and new output directory"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
set f [open $out/vendor-cells.txt w]
puts $f "checkpoint=$dcp"
puts $f "diagnostic_only=true"
foreach pattern {*sync_gen34/sync_vec*sync_cell_i/sync_reg* *sync_mac_in_detect/sync_vec*sync_cell_i/sync_reg* *U_TXOUTCLK_FREQ_COUNTER/freq_cnt_o_reg* *U_TXOUTCLK_FREQ_COUNTER/testclk_en_dly* *U_TXOUTCLK_FREQ_COUNTER/testclk_cnt_reg* *U_TXOUTCLK_FREQ_COUNTER/hold_clk_reg*} {
 set cells [get_cells -hierarchical -quiet -filter "NAME =~ $pattern"]
 puts $f "PATTERN $pattern COUNT [llength $cells]"
 if {[llength $cells] == 0} {error "Missing expected vendor CDC structure: $pattern"}
 foreach cell [lsort $cells] {
  puts $f "CELL $cell"
  foreach prop {REF_NAME ASYNC_REG LOC BEL} {puts $f "  $prop=[get_property $prop $cell]"}
  foreach pin [get_pins -of_objects $cell] {
   if {[get_property REF_PIN_NAME $pin] eq "C"} {
    foreach clk [get_clocks -quiet -of_objects $pin] {puts $f "  CLOCK $clk PERIOD=[get_property PERIOD $clk]"}
   }
   foreach net [get_nets -quiet -of_objects $pin] {
    puts $f "  PIN $pin NET $net"
    foreach driver [get_pins -quiet -of_objects $net -filter {DIRECTION == OUT}] {puts $f "    DRIVER $driver"}
   }
  }
 }
}
close $f
close_design
puts "VENDOR CDC INSPECTION COMPLETE: no properties or constraints changed"
exit
