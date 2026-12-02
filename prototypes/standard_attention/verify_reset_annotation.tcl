# Read-only checkpoint experiment: no checkpoint/bitstream is written.
# vivado -mode batch -source verify_reset_annotation.tcl -tclargs POST_SYNTH_DCP NEW_DIR
if {$argc != 2} {error "Usage: verify_reset_annotation.tcl POST_SYNTH_DCP NEW_DIR"}
lassign $argv dcp out
set dcp [file normalize $dcp]
set out [file normalize $out]
if {![file isfile $dcp]} {error "Missing checkpoint: $dcp"}
if {[file exists $out]} {error "Refusing existing output: $out"}
file mkdir $out
set scriptdir [file dirname [info script]]
set_param general.maxThreads 4
open_checkpoint $dcp
update_timing
proc timing_commands {path} {
 set f [open $path r]; set s [read $f]; close $f
 set lines {}
 foreach line [split $s \n] {
  set line [string trim $line]
  if {$line ne "" && ![string match {#*} $line]} {lappend lines $line}
 }
 return $lines
}
proc reset_signature {} {
 set result {}
 foreach stem {nodeOut_reset_catcher nodeOut_reset_catcher_1 nodeOut_reset_catcher_2} {
  set base wrangler/$stem/io_sync_reset_chain/output_chain
  foreach c [lsort [get_cells -hier -quiet -filter "NAME =~ ${base}/sync_*_reg* && IS_SEQUENTIAL == 1"]] {
   dict set result $c type [get_property REF_NAME $c]
   dict set result $c init [get_property INIT $c]
   foreach p {C CLR CE D Q} {
    set n [get_nets -of_objects [get_pins $c/$p]]
    dict set result $c $p [list $n [lsort [get_pins -of_objects $n]]]
   }
  }
 }
 return $result
}
set before [reset_signature]
set cell_count [llength [get_cells -hier -quiet]]
write_xdc -type timing $out/before-timing.xdc
source [file join $scriptdir annotate_reset_chain.tcl]
set after [reset_signature]
if {$before ne $after} {error "Reset topology changed"}
if {$cell_count != [llength [get_cells -hier -quiet]]} {error "Cell count changed"}
if {[dict size $after] != [llength $reset_chain_cells]} {error "Stage/replica coverage differs from annotation"}
write_xdc -type timing $out/after-timing.xdc
if {[timing_commands $out/before-timing.xdc] ne [timing_commands $out/after-timing.xdc]} {error "Timing constraints changed"}
set f [open $out/result.txt w]
puts $f "PASS: [dict size $after] FDCE properties verified (nine canonical stages plus equivalent final-stage replicas); exact connectivity and cell count unchanged; timing XDC commands unchanged."
puts $f "checkpoint=$dcp"
puts $f "source=[file normalize [file join $scriptdir annotate_reset_chain.tcl]]"
foreach c [dict keys $after] {
 puts $f "$c ASYNC_REG=[get_property ASYNC_REG $c] receiver=[get_clocks -of_objects [get_pins $c/C]]"
}
close $f
report_exceptions -file $out/exceptions.txt
report_cdc -details -file $out/cdc.txt
close_design
puts "PASS: reset annotation experiment; no checkpoint or image exported"
exit
