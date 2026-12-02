open_checkpoint /tmp/fsa-nm37-standard-implementation.QhXNqj/design/obj/post_route.dcp
report_exceptions -file /tmp/met1-reset-exceptions.txt
foreach c [get_cells -hier -filter {NAME =~ wrangler/*/io_sync_reset_chain/output_chain/sync* && IS_SEQUENTIAL == 1}] {
 puts "CELL $c REF=[get_property REF_NAME $c] INIT=[get_property INIT $c] ASYNC=[get_property ASYNC_REG $c]"
 foreach p {C CLR CE D} {
 set ns [get_nets -segments -of_objects [get_pins $c/$p]]
 puts "PIN $p NETS=$ns DRIVERS=[get_pins -leaf -of_objects $ns -filter {DIRECTION == OUT}]"
 }
}
