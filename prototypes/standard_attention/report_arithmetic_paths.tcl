# Read-only component timing diagnosis from an existing checkpoint.
if {$argc < 2 || $argc > 3} {error "expected DCP NEW_REPORT_DIRECTORY ?ORIGINAL_SHELL_SDC?"}
lassign $argv dcp out sdc
if {[file exists $out]} {error "refusing existing report directory"}
file mkdir $out
set_param general.maxThreads 4
open_checkpoint $dcp
if {$sdc ne ""} {
 if {![file isfile $sdc]} {error "missing original shell constraints"}
 read_xdc $sdc
}
report_clocks -file [file join $out clocks.txt]
puts "DIAGNOSTIC ONLY: restored DCP clocks must be checked; infinite slack is not a timing pass"
foreach block {online pv norm finalize} {
 set regs [get_cells -quiet -hier -filter [format {NAME =~ */%s/* && (REF_NAME == FDRE || REF_NAME == FDSE)} $block]]
 if {[llength $regs]==0} {error "missing register group $block"}
 report_timing -from $regs -to $regs -delay_type max -max_paths 10 -input_pins -file [file join $out ${block}_setup.txt]
}
close_design
puts "MEASUREMENT COMPLETE: internal register groups only, not all cross-block paths"
exit
