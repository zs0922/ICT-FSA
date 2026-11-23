# Read-only diagnosis: inspect actual implemented reset synchronizer cells/nets.
# Never annotates, changes constraints, rewrites a checkpoint or exports an image.
if {$argc != 2} {error "Usage: inspect_reset_chain.tcl DCP NEW_OUTPUT_DIR"}
lassign $argv dcp out
set dcp [file normalize $dcp]
set out [file normalize $out]
if {![file isfile $dcp]} {error "Missing checkpoint: $dcp"}
if {[file exists $out]} {error "Output already exists: $out"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
set cells [get_cells -hierarchical -quiet -filter {NAME =~ wrangler/nodeOut_reset_catcher_2/io_sync_reset_chain/output_chain/sync_*_reg}]
if {[llength $cells] != 3} {error "Expected exactly three reset-chain flops, found [llength $cells]"}
set f [open $out/chain.txt w]
puts $f "checkpoint=$dcp"
puts $f "diagnostic_only=true"
foreach cell [lsort $cells] {
 puts $f "CELL $cell"
 foreach prop {REF_NAME ASYNC_REG DONT_TOUCH LOC BEL} {
  puts $f "  $prop=[get_property $prop $cell]"
 }
 foreach pin [get_pins -of_objects $cell] {
  puts $f "  PIN $pin direction=[get_property DIRECTION $pin]"
  foreach net [get_nets -of_objects $pin] {
   puts $f "    NET $net"
   foreach endpoint [get_pins -of_objects $net] {puts $f "      $endpoint"}
  }
 }
}
close $f
report_cdc -details -file $out/cdc.txt
close_design
puts "RESET INSPECTION COMPLETE: no properties or constraints changed"
exit
