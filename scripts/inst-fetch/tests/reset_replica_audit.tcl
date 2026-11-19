# Exercise the strict replica identity boundary without Vivado.
source [file join [file dirname [info script]] ../../nm37-a150/reset_audit.tcl]
set original wrangler/deglitched_deglitch/reg_0_reg
set replica ${original}_replica
set cells [dict create]
foreach c [list $original $replica] {
 dict set cells $c [dict create REF_NAME FDPE INIT 1'b0 IS_C_INVERTED 0 IS_D_INVERTED 0 IS_PRE_INVERTED 0 ASYNC_REG 0 DONT_TOUCH 0]
 foreach role {C CE D PRE} {dict set wires $c/$role [list upstream/$role]}
}
proc get_cells {args} {
 global cells
 set name [lindex $args end]
 if {[dict exists $cells $name]} {return [list $name]}
 return {}
}
proc get_property {key object} {
 global cells
 if {$key eq "REF_PIN_NAME"} {return [file tail $object]}
 return [dict get $cells $object $key]
}
proc list_property {c} {global cells; return [dict keys [dict get $cells $c]]}
proc get_pins {args} {
 set c [lindex $args [expr {[lsearch -exact $args -of_objects]+1}]]
 set filter [lindex $args end]
 if {$filter eq "DIRECTION == IN"} {return [list $c/C $c/CE $c/D $c/PRE]}
 return [list $c/[lindex $filter end]]
}
rename reset_audit::drivers reset_audit::real_drivers
proc reset_audit::drivers {p} {global wires; return [dict get $wires $p]}
proc accept {} {
 global original replica
 if {[reset_audit::canonical_clr_driver $replica/Q] ne "$original/Q"} {error "Replica not normalized"}
}
proc reject {} {
 global replica
 if {![catch {reset_audit::canonical_clr_driver $replica/Q}]} {error "Non-equivalent replica accepted"}
}
accept
set count 1
foreach key {INIT REF_NAME IS_C_INVERTED IS_D_INVERTED IS_PRE_INVERTED ASYNC_REG DONT_TOUCH} {
 set saved [dict get $cells $replica $key]
 dict set cells $replica $key INVALID
 reject
 dict set cells $replica $key $saved
 incr count
}
foreach role {C CE D PRE} {
 set saved [dict get $wires $replica/$role]
 dict set wires $replica/$role [list changed/$role]
 reject
 dict set wires $replica/$role [list upstream/$role extra/$role]
 reject
 dict set wires $replica/$role $saved
 incr count 2
}
set saved [dict get $cells $replica IS_D_INVERTED]
dict unset cells $replica IS_D_INVERTED
reject
dict set cells $replica IS_D_INVERTED $saved
incr count
# Unrecognized drivers stay distinct, never silently normalize by suffix.
foreach name {other/reg_0_reg_replica/Q wrangler/deglitched_deglitch/reg_1_reg_replica/Q} {
 if {[reset_audit::canonical_clr_driver $name] ne $name} {error "Unknown driver normalized"}
 incr count
}
accept
puts "PASS: $count replica identity/negative checks (mock netlist API; real DCP audit is separate)"
