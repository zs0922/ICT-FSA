# Source in the implemented design after clocks are active. Read-only, fail closed.
# Unlike reopened post_synth evidence, missing active timing clocks is an error.
update_timing
set reset_domain_count 0
set reset_replica_count 0
set reset_buffer_count 0
proc reset_leaf_driver {cell pin} {
 set nets [get_nets -quiet -segments -of_objects [get_pins -quiet $cell/$pin]]
 set drivers [get_pins -quiet -leaf -of_objects $nets -filter {DIRECTION == OUT}]
 if {[llength $drivers] != 1} {error "Missing/ambiguous reset driver: $cell/$pin drivers=$drivers"}
 return $drivers
}
foreach {stem expected} {
 nodeOut_reset_catcher clk_out1_harnessSysPLL
 nodeOut_reset_catcher_1 clk_out2_harnessSysPLL
 nodeOut_reset_catcher_2 _pcie_io_clocks_axi_aclk
} {
 set canonical {}
 foreach i {0 1 2} {
  set cell [get_cells -quiet wrangler/$stem/io_sync_reset_chain/output_chain/sync_${i}_reg]
  if {[llength $cell] != 1 || [get_property REF_NAME $cell] ne "FDCE"} {error "Missing reset stage $stem/$i"}
  lappend canonical $cell
  set clocks [get_clocks -quiet -of_objects [get_pins $cell/C]]
  if {[llength $clocks] != 1 || [get_property NAME $clocks] ne $expected} {error "Reset clock mismatch: $cell observed=$clocks expected=$expected"}
  if {![get_property ASYNC_REG $cell]} {error "Missing ASYNC_REG: $cell"}
  puts "RESET_DOMAIN_PASS: $cell clock=$clocks ASYNC_REG=1"
  incr reset_domain_count
 }
 set base wrangler/$stem/io_sync_reset_chain/output_chain
 foreach cell [get_cells -hier -quiet -filter "NAME =~ ${base}/sync_*_reg* && IS_SEQUENTIAL == 1"] {
  if {[lsearch -exact $canonical $cell] >= 0} {continue}
  # Vivado marks BUFGCE IS_SEQUENTIAL too; it is a distribution buffer,
  # not an additional synchronizer stage. Validate it separately, never skip it.
  if {[get_property REF_NAME $cell] eq "BUFGCE"} {
   if {![regexp {^(sync_0_reg_rep(__[0-9]+)?)_bufg_place$} [file tail $cell] ignored parent]} {error "Unknown reset buffer: $cell"}
   set parent_cell [get_cells -quiet ${base}/$parent]
   if {[llength $parent_cell] != 1 || [get_property REF_NAME $parent_cell] ne "FDCE"} {error "Missing reset buffer source: $cell"}
   if {[reset_leaf_driver $cell I] ne "${base}/$parent/Q"} {error "Reset buffer input mismatch: $cell"}
   set enable_driver [reset_leaf_driver $cell CE]
   if {[get_property REF_NAME [get_cells -of_objects $enable_driver]] ne "VCC"} {error "Reset buffer enable not constant one: $cell"}
   if {[get_property CE_TYPE $cell] ne "ASYNC"} {error "Unexpected reset buffer CE_TYPE: $cell"}
   # Routed netlists expose inversion on pins, not cell HDL parameters.
   foreach pin {I CE} {
    set value [get_property IS_INVERTED [get_pins $cell/$pin]]
    if {$value ne "0"} {error "Inverted/unknown reset buffer pin: $cell/$pin IS_INVERTED=$value"}
    puts "RESET_BUFFER_PROPERTY_PASS: $cell/$pin IS_INVERTED=$value"
   }
   puts "RESET_BUFFER_PASS: $cell input=${base}/$parent/Q CE=VCC noninverting"
   incr reset_buffer_count
   continue
  }
  if {![regexp {^sync_0_reg_rep(__[0-9]+)?(_replica(_[0-9]+)?)?$} [file tail $cell]]} {error "Unknown reset replica: $cell"}
  if {[get_property REF_NAME $cell] ne "FDCE" || [get_property INIT $cell] ne [get_property INIT [lindex $canonical 0]]} {error "Replica type/INIT mismatch: $cell"}
  foreach pin {C CLR CE D} {
   if {[reset_leaf_driver $cell $pin] ne [reset_leaf_driver [lindex $canonical 0] $pin]} {error "Replica input mismatch: $cell/$pin"}
  }
  set clocks [get_clocks -quiet -of_objects [get_pins $cell/C]]
  if {[llength $clocks] != 1 || [get_property NAME $clocks] ne $expected} {error "Replica clock mismatch: $cell observed=$clocks expected=$expected"}
  if {![get_property ASYNC_REG $cell]} {error "Missing ASYNC_REG on replica: $cell"}
  puts "RESET_REPLICA_DOMAIN_PASS: $cell clock=$clocks ASYNC_REG=1"
  incr reset_replica_count
 }
}
if {$reset_domain_count != 9} {error "Incomplete reset timing-domain audit"}
puts "PASS: nine canonical stages and $reset_replica_count final-stage replicas have exact implemented timing clocks and ASYNC_REG; $reset_buffer_count verified noninverting distribution buffers"
