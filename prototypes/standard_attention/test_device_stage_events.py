#!/usr/bin/env python3
"""Exercise observation categories with arithmetic protocol stubs, not numerical proof.

No generated arithmetic or FPGA is required. Production arithmetic regressions
remain mandatory separately. Both normalization compile-time variants run.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
STUBS = r'''
module FMA(input logic clock,reset,input logic [31:0] io_a,io_b,io_c,output logic [31:0] io_out);
 assign io_out=0;
endmodule
module PVArithmetic(input logic clock,reset,input logic [31:0] io_a,io_b,io_c,
 output logic [31:0] io_out,output logic underflow);
 assign io_out=0;assign underflow=0;
endmodule
module OnlineSoftmaxArithmetic(input logic clock,reset,input logic [31:0] io_x,io_y,io_a,io_b,io_c,
 input logic [31:0] io_delta_input,io_base2_input,
 output logic [31:0] io_delta,io_base2,io_exp_result,io_fma_result);
 assign io_delta=0;assign io_base2=0;assign io_exp_result=32'h3f800000;assign io_fma_result=32'h3f800000;
endmodule
'''
STUBS += '''module NormalizeArithmetic(input logic clock,reset,input logic [31:0] io_denominator,
input logic io_reciprocal_enable,output logic io_reciprocal_valid,output logic [31:0] io_reciprocal,\n'''
STUBS += ',\n'.join(f'input logic [31:0] io_numerator_{i},io_factors_{i},output logic [31:0] io_result_{i}' for i in range(16))
STUBS += ');\n logic [1:0] delay;\n always_ff @(posedge clock) if(reset || !io_reciprocal_enable) delay<=0; else delay<={delay[0],1\'b1};\n'
STUBS += "assign io_reciprocal_valid=delay[1];assign io_reciprocal=32'h3f800000;\n"
STUBS += '\n'.join(f'assign io_result_{i}=0;' for i in range(16)) + '\nendmodule\n'
BENCH = r'''
module event_test;
 logic clk=0,reset=1;
 logic [3:0] bv=0,br,iv=0,ir,ov,orr=0,done,error;
 logic [2:0] pc[4];logic [3:0] aa;
 logic [7:0] dim=16;
 logic [3:0] idx=0;
 logic [511:0] maxima=0;
 logic vv=0,vr;logic [7:0] vidx=0;
 logic [15:0] keep=16'hb;
 logic mac;logic [4:0] lanes;
 integer pv_issues=0,pv_lanes=0,pv_wait=0,pv_residency=0;
 integer seen[4][7];
 score_finalize score(.clk(clk),.reset(reset),.begin_valid(bv[0]),.begin_ready(br[0]),
 .head_dim(dim),.causal(1'b0),.query_base(32'd0),.key_base(32'd0),.query_end(32'd16),.kv_length(32'd16),
 .in_valid(iv[0]),.in_ready(ir[0]),.in_bits(512'd0),.in_index(idx),
 .out_valid(ov[0]),.out_ready(orr[0]),.out_bits(),.out_keep(),.out_index(),.max_bits(),.max_valid(),
 .tile_done(done[0]),.protocol_error(error[0]),.perf_class(pc[0]),.perf_arith_active(aa[0]));
 online_softmax online(.clk(clk),.reset(reset),.begin_valid(bv[1]),.begin_ready(br[1]),.fresh(1'b1),
 .tile_max_bits(maxima),.tile_max_valid(16'hb),.in_valid(iv[1]),.in_ready(ir[1]),
 .in_bits(512'd0),.in_keep(16'hb),.in_index(idx),.out_valid(ov[1]),.out_ready(orr[1]),
 .out_bits(),.out_keep(),.out_index(),.alpha_bits(),.max_bits(),.denominator_bits(),.max_valid(),
 .tile_done(done[1]),.protocol_error(error[1]),.busy(),.perf_class(pc[1]),.perf_arith_active(aa[1]));
 pv_accumulate pv(.clk(clk),.reset(reset),.begin_valid(bv[2]),.begin_ready(br[2]),.value_dim(dim),
 .fresh(1'b1),.alpha_bits(512'd0),.row_valid(16'hb),.weight_valid(iv[2]),.weight_ready(ir[2]),
 .weight_bits(512'd0),.weight_keep(keep),.weight_index(idx),.value_valid(vv),.value_ready(vr),
 .value_bits(512'd0),.value_index(vidx),.out_valid(ov[2]),.out_ready(orr[2]),.out_bits(),.out_index(),
 .tile_done(done[2]),.protocol_error(error[2]),.perf_class(pc[2]),.perf_arith_active(aa[2]),
 .perf_mac_issue(mac),.perf_mac_lanes(lanes));
 normalize norm(.clk(clk),.reset(reset),.begin_valid(bv[3]),.begin_ready(br[3]),.value_dim(dim),
 .denominator({384'd0,32'h3f800000,32'd0,32'h3f800000,32'h3f800000}),.row_valid(16'hb),.in_valid(iv[3]),.in_ready(ir[3]),
 .numerator(512'd0),.in_index({3'd0,idx}),.out_valid(ov[3]),.out_ready(orr[3]),.out_bits(),.out_index(),
 .done(done[3]),.protocol_error(error[3]),.busy(),.perf_class(pc[3]),.perf_arith_active(aa[3]));
 task automatic step;
  #1;clk=1;#1;clk=0;#1;
 endtask
 task automatic start(input integer n);
  assert(br[n]) else $fatal(1,"stage %0d begin unavailable",n);
  bv[n]=1;#1;assert(pc[n]==1) else $fatal(1,"begin not progress");step();bv[n]=0;#1;
 endtask
 task automatic wait_input(input integer n);
  integer timeout_count;timeout_count=0;
  while(!ir[n] && timeout_count<500) begin step();timeout_count++;end
  assert(ir[n]) else $fatal(1,"input timeout %0d",n);
 endtask
 task automatic stall_output(input integer n);
  integer timeout_count;timeout_count=0;
  while(!ov[n] && timeout_count<2000) begin step();timeout_count++;end
  assert(ov[n]) else $fatal(1,"output timeout %0d",n);
  repeat(4) begin assert(pc[n]==4) else $fatal(1,"output backpressure classification %0d",n);step();end
 endtask
 task automatic drain(input integer n);
  integer timeout_count;orr[n]=1;timeout_count=0;#1;
  while(!done[n] && timeout_count<500) begin step();timeout_count++;end
  assert(done[n] && !error[n]) else $fatal(1,"completion timeout/fault %0d",n);
  step();orr[n]=0;
 endtask
 always @(posedge clk) begin
  for(integer n=0;n<4;n++) begin
   assert(pc[n]<=6) else $fatal(1,"unclassified state");
   if(reset) assert(pc[n]==0 && !aa[n]) else $fatal(1,"reset observation not zero");
   else begin
    seen[n][pc[n]]=seen[n][pc[n]]+1;
    if(pc[n]==3) assert(aa[n]) else $fatal(1,"pipeline wait must show arithmetic residency");
   end
  end
  if(!reset) begin
   if(mac) begin pv_issues++;pv_lanes+=int'(lanes);assert(pc[2]==1 && aa[2]);end
   else assert(lanes==0) else $fatal(1,"lane count valid outside MAC issue");
   if(pc[2]==3) pv_wait++;
   if(aa[2]) pv_residency++;
  end else assert(!mac && lanes==0);
 end
 initial begin
  for(integer n=0;n<4;n++) for(integer c=0;c<7;c++) seen[n][c]=0;
  step();step();reset=0;step();
  for(integer n=0;n<3;n++) begin
   start(n);repeat(3) begin assert(pc[n]==2);step();end
   for(integer k=0;k<16;k++) begin
    wait_input(n);idx=4'(k);keep=k%2==0 ? 16'hb : 16'h1;iv[n]=1;step();iv[n]=0;
   end
   if(n==2) begin
    for(integer f=0;f<16;f++) begin
     while(!vr) step();
     repeat(3) begin assert(pc[2]==2);step();end
     vv=1;vidx=8'(f);step();vv=0;
    end
   end
   stall_output(n);drain(n);
  end
  assert(pv_issues==256) else $fatal(1,"MAC issue count %0d",pv_issues);
  assert(pv_lanes==512) else $fatal(1,"MAC kept lane count %0d",pv_lanes);
  assert(pv_wait==544 && pv_residency==1360) else $fatal(1,"PV schedule wait/residency %0d/%0d",pv_wait,pv_residency);
  start(3);wait_input(3);
  repeat(3) begin assert(pc[3]==2);step();end
  for(integer f=0;f<16;f++) begin
   wait_input(3);iv[3]=1;idx=4'(f);step();iv[3]=0;
   if(f==0) begin stall_output(3);orr[3]=1;end
  end
  drain(3);
  // Reject bad descriptors; observing FAULT must not recover control.
  dim=17;maxima={16{32'h7f800000}};
  for(integer n=0;n<4;n++) begin
   start(n);assert(error[n] && pc[n]==6) else $fatal(1,"fault missing %0d",n);
  end
  repeat(3) step();reset=1;step();reset=0;step();
  for(integer n=0;n<4;n++) begin
   assert(pc[n]==0 && !aa[n] && !error[n]);
   for(integer c=0;c<7;c++)
    assert(seen[n][c]>0) else $fatal(1,"stage %0d category %0d unexercised",n,c);
  end
  $display("PASS: four leaf categories, reset/fault, input/output stalls, PV 256 issues / 512 kept lanes; arithmetic stubs only");
  $finish;
 end
 initial begin #100000;$fatal(1,"global timeout");end
endmodule
'''

def main():
    tool = shutil.which('verilator')
    if not tool:
        raise SystemExit('verilator is required')
    out = Path(tempfile.mkdtemp(prefix='sa01-stage-events-'))
    print(f'Logs and binaries: {out}', flush=True)
    (out / 'arithmetic_stubs.sv').write_text(STUBS)
    (out / 'event_test.sv').write_text(BENCH)
    for pipelined in (False, True):
        name = 'pipelined' if pipelined else 'combinational'
        defs = ['+define+FSA_ONLINE_INTERNAL_PIPELINE']
        if pipelined:
            defs += ['+define+FSA_NORMALIZE_PRODUCT_PIPELINE']
        cmd = [tool, '--binary', '--timing', '--assert', '-Wno-fatal', '--top-module', 'event_test',
               '--Mdir', str(out / name), *defs, str(out / 'event_test.sv'), str(out / 'arithmetic_stubs.sv'),
               *(str(HERE / f'{s}.sv') for s in ('score_finalize', 'online_softmax', 'pv_accumulate', 'normalize'))]
        with (out / f'{name}-build.log').open('w') as log:
            subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        with (out / f'{name}-test.log').open('w') as log:
            subprocess.run([str(out / name / 'Vevent_test')], stdout=log, stderr=subprocess.STDOUT, check=True)
        print((out / f'{name}-test.log').read_text(), end='')

if __name__ == '__main__':
    main()
