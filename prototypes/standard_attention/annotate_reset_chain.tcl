# Call after synthesis, before implementation. Applies to the audited NM37
# XDMA reset-release chain only. No timing exceptions or logic changes.
set reset_chain_base wrangler/nodeOut_reset_catcher_2/io_sync_reset_chain/output_chain
set reset_chain_cells {}
foreach index {0 1 2} {
 set cell [get_cells -quiet ${reset_chain_base}/sync_${index}_reg]
 if {[llength $cell] != 1 || [get_property REF_NAME $cell] ne "FDCE"} {
  error "Reset chain changed: expected one FDCE at index $index"
 }
 lappend reset_chain_cells $cell
}
# Refuse to annotate a similarly named but differently connected circuit.
foreach pin {C CLR CE} {
 set nets {}
 foreach cell $reset_chain_cells {
  set net [get_nets -quiet -of_objects [get_pins $cell/$pin]]
  if {[llength $net] != 1} {error "Missing/ambiguous reset-chain $pin net"}
  lappend nets $net
 }
 if {[llength [lsort -unique $nets]] != 1} {error "Reset chain $pin is not shared"}
}
foreach {from to} {2 1 1 0} {
 set q [get_nets -of_objects [get_pins ${reset_chain_base}/sync_${from}_reg/Q]]
 set d [get_nets -of_objects [get_pins ${reset_chain_base}/sync_${to}_reg/D]]
 if {$q ne $d} {error "Reset chain order changed: $from -> $to"}
}
set first_d [get_nets -of_objects [get_pins ${reset_chain_base}/sync_2_reg/D]]
set first_ce [get_nets -of_objects [get_pins ${reset_chain_base}/sync_2_reg/CE]]
if {$first_d ne $first_ce} {error "First reset-release stage no longer shares constant-one enable"}
set drivers [get_cells -of_objects [get_pins -of_objects $first_d -filter {DIRECTION == OUT}]]
if {[llength $drivers] != 1 || [get_property REF_NAME $drivers] ne "VCC"} {
 error "First reset-release input is not constant one"
}
set_property ASYNC_REG TRUE $reset_chain_cells
foreach cell $reset_chain_cells {
 if {![get_property ASYNC_REG $cell]} {error "ASYNC_REG annotation failed: $cell"}
}
puts "ANNOTATED: three verified NM37 XDMA reset-release FDCEs; no timing exceptions added"
