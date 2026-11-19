# vivado -mode batch -source verify_reset_replica.tcl -tclargs INPUT_DCP NEW_OUTPUT
if {$argc != 2} {error "Expected placed DCP and unused evidence directory"}
set dcp [file normalize [lindex $argv 0]]
set out [file normalize [lindex $argv 1]]
if {[file exists $out]} {error "Preserve existing evidence; select a fresh output"}
file mkdir $out
source [file join [file dirname [info script]] ../nm37-a150/reset_audit.tcl]
cd $out
set_param general.maxThreads 4
open_checkpoint $dcp
set base wrangler/deglitched_deglitch/reg_0_reg
set replica ${base}_replica
if {[reset_audit::replica_signature [get_cells $base]] ne [reset_audit::replica_signature [get_cells $replica]]} {error "Actual replica signature mismatch"}
set state [reset_audit::snapshot validated-before.dict]
reset_audit::compare $state $state validated-self-comparison.txt
set f [open actual-replica-signatures.txt w]
puts $f "$base: [reset_audit::replica_signature [get_cells $base]]"
puts $f "$replica: [reset_audit::replica_signature [get_cells $replica]]"
close $f
# Mutate only this in-memory audit instance; never write a checkpoint.
set saved [get_property INIT [get_cells $replica]]
set_property INIT 1'b0 [get_cells $replica]
if {$saved eq "1'b0"} {set_property INIT 1'b1 [get_cells $replica]}
if {![catch {reset_audit::canonical_clr_driver $replica/Q}]} {error "Actual INIT mismatch accepted"}
set_property INIT $saved [get_cells $replica]
if {[reset_audit::canonical_clr_driver $replica/Q] ne "$base/Q"} {error "Restored replica rejected"}
set f [open validation-passed.txt w]
puts $f "PASS: actual placed DCP replica input/INIT/inversion/attributes equivalence, full reset snapshot, and negative INIT test; no checkpoint mutated on disk."
close $f
exit
