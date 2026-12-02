# Source in the implemented design after clocks are active. Read-only, fail closed.
# Unlike reopened post_synth evidence, missing active timing clocks is an error.
update_timing
set reset_domain_count 0
set reset_replica_count 0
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
  if {![regexp {^sync_0_reg_rep(__[0-9]+)?(_replica(_[0-9]+)?)?$} [file tail $cell]]} {error "Unknown reset replica: $cell"}
  if {[get_property REF_NAME $cell] ne "FDCE" || [get_property INIT $cell] ne [get_property INIT [lindex $canonical 0]]} {error "Replica type/INIT mismatch: $cell"}
  set clocks [get_clocks -quiet -of_objects [get_pins $cell/C]]
  if {[llength $clocks] != 1 || [get_property NAME $clocks] ne $expected} {error "Replica clock mismatch: $cell observed=$clocks expected=$expected"}
  if {![get_property ASYNC_REG $cell]} {error "Missing ASYNC_REG on replica: $cell"}
  puts "RESET_REPLICA_DOMAIN_PASS: $cell clock=$clocks ASYNC_REG=1"
  incr reset_replica_count
 }
}
if {$reset_domain_count != 9} {error "Incomplete reset timing-domain audit"}
puts "PASS: nine canonical stages and $reset_replica_count final-stage replicas have exact implemented timing clocks and ASYNC_REG"
