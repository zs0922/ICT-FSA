# Isolated synthesis only. args: frozen input directory, baseline|n4, output directory.
set inputs [file normalize [lindex $argv 0]]
set variant [lindex $argv 1]
set out [file normalize [lindex $argv 2]]
file mkdir $out
set_param general.maxThreads 4
set part xcvu37p_CIV-fsvh2892-2L-e
create_project -in_memory -part $part
read_verilog -sv [file join $inputs PVArithmetic.sv]
if {$variant eq "baseline"} {
  set top pv_accumulate
  read_verilog -sv [file join $inputs pv_accumulate.sv]
} elseif {$variant eq "n4"} {
  set top pv_accumulate_interleaved
  read_verilog -sv [file join $inputs pv_accumulate_interleaved.sv]
} else {error "unknown variant"}
read_xdc [file join $inputs clock.xdc]
synth_design -mode out_of_context -top $top -part $part -flatten_hierarchy rebuilt
report_utilization -file [file join $out utilization.txt]
report_utilization -hierarchical -file [file join $out utilization-hier.txt]
report_timing_summary -file [file join $out timing-synth.txt]
set f [open [file join $out memory-cells.tsv] w]
puts $f "name\tref_name"
foreach c [get_cells -hier -filter {REF_NAME =~ RAM* || REF_NAME =~ URAM*}] {
 puts $f "$c\t[get_property REF_NAME $c]"
}
close $f
write_checkpoint -force [file join $out synthesized.dcp]
