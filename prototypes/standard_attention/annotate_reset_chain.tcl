# Post-synthesis reset-release attributes only. No logic, stage, or exception change.
# Validate all three NM37 clock domains before changing any property (fail closed).
# post_synth checkpoints need timing propagation before clock-pin queries.
update_timing
set reset_chain_specs {
 {nodeOut_reset_catcher clk_out1_harnessSysPLL harnessSysPLL/clk_out1}
 {nodeOut_reset_catcher_1 clk_out2_harnessSysPLL harnessSysPLL/clk_out2}
 {nodeOut_reset_catcher_2 _pcie_io_clocks_axi_aclk pcie/blackbox/axi_aclk}
}
set reset_chain_cells {}
set reset_chain_seen_clocks {}
foreach spec $reset_chain_specs {
 lassign $spec catcher expected_clock expected_pin
 set base wrangler/$catcher/io_sync_reset_chain/output_chain
 set chain {}
 foreach index {0 1 2} {
  set cell [get_cells -quiet ${base}/sync_${index}_reg]
  if {[llength $cell] != 1 || [get_property REF_NAME $cell] ne "FDCE"} {
   error "Reset chain changed: expected one FDCE at $base index $index"
  }
  lappend chain $cell
 }
 set discovered [get_cells -quiet -hierarchical -filter "NAME =~ ${base}/sync_*_reg* && IS_SEQUENTIAL == 1"]
 set replicas {}
 foreach cell $discovered {
  if {[lsearch -exact $chain $cell] >= 0} {continue}
  set leaf [file tail $cell]
  if {![regexp {^sync_0_reg_rep(__[0-9]+)?$} $leaf]} {error "Unknown reset stage/replica: $cell"}
  if {[get_property REF_NAME $cell] ne "FDCE" || [get_property INIT $cell] ne [get_property INIT [lindex $chain 0]]} {error "Non-equivalent reset replica type/INIT: $cell"}
  foreach pin {C CLR CE D} {
   if {[get_nets -of_objects [get_pins $cell/$pin]] ne [get_nets -of_objects [get_pins [lindex $chain 0]/$pin]]} {error "Non-equivalent reset replica $pin: $cell"}
  }
  lappend replicas $cell
 }
 foreach pin {C CLR CE} {
  set nets {}
  foreach cell $chain {
   set net [get_nets -quiet -of_objects [get_pins $cell/$pin]]
   if {[llength $net] != 1} {error "Missing/ambiguous $base $pin net"}
   lappend nets $net
  }
  if {[llength [lsort -unique $nets]] != 1} {error "Reset chain $base $pin is not shared"}
 }
 foreach {from to} {2 1 1 0} {
  set q [get_nets -of_objects [get_pins ${base}/sync_${from}_reg/Q]]
  set d [get_nets -of_objects [get_pins ${base}/sync_${to}_reg/D]]
  if {$q ne $d} {error "Reset chain order changed: $base $from -> $to"}
 }
 set first_d [get_nets -of_objects [get_pins ${base}/sync_2_reg/D]]
 set first_ce [get_nets -of_objects [get_pins ${base}/sync_2_reg/CE]]
 if {$first_d ne $first_ce} {error "First stage does not share constant enable: $base"}
 set drivers [get_cells -of_objects [get_pins -of_objects $first_d -filter {DIRECTION == OUT}]]
 if {[llength $drivers] != 1 || [get_property REF_NAME $drivers] ne "VCC"} {error "Reset input is not constant one: $base"}
 set endpoint [get_pins -quiet $expected_pin]
 if {[llength $endpoint] != 1} {error "Missing exact domain output $expected_pin"}
 set expected_nets [lsort [get_nets -segments -of_objects $endpoint]]
 set actual_nets [lsort [get_nets -segments -of_objects [get_pins ${base}/sync_0_reg/C]]]
 if {![llength $actual_nets] || $actual_nets ne $expected_nets} {error "Clock connectivity does not match exact domain output: $base -> $expected_pin"}
 set clock_driver [get_pins -leaf -of_objects $actual_nets -filter {DIRECTION == OUT}]
 if {[llength $clock_driver] != 1} {error "Ambiguous leaf clock driver: $base $clock_driver"}
 set clocks [get_clocks -quiet -of_objects [get_pins ${base}/sync_0_reg/C]]
 if {[llength $clocks] && ([llength $clocks] != 1 || [get_property NAME $clocks] ne $expected_clock)} {error "Unexpected receiving clock for $base: $clocks; expected $expected_clock"}
 # Reopened post_synth DCP can retain deferred top-level XDC without active
 # primary clock objects. Exact connected domain outputs are checked above;
 # timing-clock identity remains mandatory in the implemented design audit.
 lappend reset_chain_seen_clocks $clock_driver
 set clr_net [get_nets -of_objects [get_pins ${base}/sync_0_reg/CLR]]
 set clr_drivers [get_pins -of_objects $clr_net -filter {DIRECTION == OUT}]
 set source_clocks {}
 foreach driver $clr_drivers {
  foreach c [get_cells -of_objects $driver] {
   foreach cp [get_pins -of_objects $c -filter {IS_CLOCK == 1}] {
    foreach clk [get_clocks -quiet -of_objects $cp] {lappend source_clocks [get_property NAME $clk]}
   }
  }
 }
 puts "VERIFIED_RESET_CHAIN: base=$base stages=3 expected_clock=$expected_clock active_clock=$clocks domain_output=$expected_pin leaf_clock_driver=$clock_driver assertion_driver=$clr_drivers source_clocks=[lsort -unique $source_clocks]"
 puts "VERIFIED_RESET_REPLICAS: base=$base count=[llength $replicas] cells=$replicas"
 set reset_chain_cells [concat $reset_chain_cells $chain $replicas]
}
if {[llength [lsort -unique $reset_chain_seen_clocks]] != 3 || [llength $reset_chain_cells] < 9} {error "Expected nine canonical FDCEs plus verified final-stage replicas in three distinct domains"}
set_property ASYNC_REG TRUE $reset_chain_cells
foreach cell $reset_chain_cells {
 if {![get_property ASYNC_REG $cell]} {error "ASYNC_REG annotation failed: $cell"}
}
puts "ANNOTATED: [llength $reset_chain_cells] verified NM37 reset-release FDCEs (nine canonical stages plus equivalent final-stage replicas) across DUT/APB/XDMA; no timing exceptions or logic changes"
