set_param general.maxThreads 4
open_checkpoint /tmp/fsa-nm37-standard-implementation.NRHb7C/design/obj/post_route.dcp
source /home/zhangsi/tmp/FSA-m1/a150-standard-attention/prototypes/standard_attention/annotate_reset_chain.tcl
report_cdc -details -file /tmp/fsa-reset-annotation01-cdc.txt
close_design
puts "PASS: annotation experiment only; no checkpoint written, no physical acceptance"
exit
