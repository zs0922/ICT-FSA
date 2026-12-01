// Standalone online softmax statistics/unnormalized weights prototype.
// Lane=query, beat=key. History belongs to ONE caller-managed query tile.
// fresh starts a new query tile; caller must not mix query identities otherwise.
module online_softmax (
 input logic clk,reset,
 input logic begin_valid, output logic begin_ready,
 input logic fresh,
 input logic [511:0] tile_max_bits, input logic [15:0] tile_max_valid,
 input logic in_valid, output logic in_ready,
 input logic [511:0] in_bits, input logic [15:0] in_keep, input logic [3:0] in_index,
 output logic out_valid, input logic out_ready,
 output logic [511:0] out_bits, output logic [15:0] out_keep, output logic [3:0] out_index,
 output logic [511:0] alpha_bits,max_bits,denominator_bits,
 output logic [15:0] max_valid,
 output logic tile_done,protocol_error,busy,
 output logic [2:0] perf_class, output logic perf_arith_active
);
 typedef enum logic [2:0] {IDLE,CAPTURE,VALIDATE,INIT,ACCUM,EMIT,FAULT} state_t;
 state_t state;
 logic [3:0] index;
 // Optional isolated experiment: FMA latency 2, EXP2 latency 3.
`ifdef FSA_INTEGRATED_ONLINE
 localparam DELTA_PHASE=2, BASE2_PHASE=5, EXP_PHASE=9, SUM_PHASE=12, COMMIT_PHASE=13;
`elsif FSA_ONLINE_INTERNAL_PIPELINE
 localparam DELTA_PHASE=2, BASE2_PHASE=5, EXP_PHASE=9, SUM_PHASE=12, COMMIT_PHASE=13;
`else
 localparam DELTA_PHASE=0, BASE2_PHASE=1, EXP_PHASE=2, SUM_PHASE=3, COMMIT_PHASE=4;
`endif
 logic [3:0] phase;
 logic [511:0] scores[0:15],weights[0:15];
 logic [15:0] keeps[0:15];
 logic [31:0] history_max[0:15],history_den[0:15];
 logic [15:0] history_valid;
 logic [31:0] old_max[0:15],old_den[0:15],declared_max[0:15],observed_max[0:15];
 logic [31:0] next_max[0:15],alpha[0:15],den[0:15];
 logic [15:0] old_valid,declared_valid,observed_valid,next_valid;
 logic [31:0] delta[0:15],base2[0:15],raw_exp[0:15],exp_value[0:15],sum[0:15];
 logic [31:0] raw_delta[0:15],raw_base2[0:15],raw_sum[0:15],selected_exp[0:15];
 logic [31:0] x[0:15],a[0:15],b[0:15],c[0:15];
 logic bad_descriptor,bad_input,bad_max,bad_arithmetic;
 function automatic logic greater(input logic [31:0] a,b);
   if(a[30:0]==0 && b[30:0]==0) greater=0;
   else if(a[31]!=b[31]) greater=!a[31];
   else if(a[31]) greater=a[30:0]<b[30:0];
   else greater=a[30:0]>b[30:0];
 endfunction
 function automatic logic equal_value(input logic [31:0] a,b);
   equal_value=(a==b) || (a[30:0]==0 && b[30:0]==0);
 endfunction
 function automatic logic finite_normal_zero(input logic [31:0] x);
   finite_normal_zero=x[30:23]!=8'hff && (x[30:23]!=0 || x[22:0]==0);
 endfunction
 assign begin_ready=!reset && state==IDLE;
 assign in_ready=!reset && state==CAPTURE;
 assign out_valid=!reset && state==EMIT;
 assign out_bits=weights[index]; assign out_keep=keeps[index]; assign out_index=index;
 assign max_valid=next_valid;
 assign busy=state!=IDLE;
 for(genvar lane=0;lane<16;lane++) begin: arithmetic
   assign max_bits[lane*32+:32]=next_max[lane];
   assign alpha_bits[lane*32+:32]=alpha[lane];
   assign denominator_bits[lane*32+:32]=den[lane];
   // Empty input operands are zeroed so masked values cannot enter arithmetic.
   assign x[lane]=state==INIT ? (old_valid[lane] ? old_max[lane] : next_max[lane]) :
      (keeps[index][lane] ? scores[index][lane*32+:32] : next_max[lane]);
   assign a[lane]=state==INIT ? old_den[lane] : den[lane];
   assign b[lane]=state==INIT ? (old_valid[lane] ? exp_value[lane] : 32'b0) : 32'h3f800000;
   assign c[lane]=state==INIT ? 32'b0 : (keeps[index][lane] ? exp_value[lane] : 32'b0);
   OnlineSoftmaxArithmetic operators(
     .clock(clk),
`ifndef FSA_INTEGRATED_ONLINE
     .reset(reset),
`endif
     .io_x(x[lane]),.io_y(next_max[lane]),.io_a(a[lane]),.io_b(b[lane]),.io_c(c[lane]),
     .io_delta_input(delta[lane]),.io_base2_input(base2[lane]),
     .io_delta(raw_delta[lane]),.io_base2(raw_base2[lane]),.io_exp_result(raw_exp[lane]),.io_fma_result(raw_sum[lane]));
   // Explicit policy: exp(+-0)=1, base-2 exponent <= -126 flushes to zero.
   assign selected_exp[lane]=delta[lane][30:0]==0 ? 32'h3f800000 :
     (base2[lane][31] && base2[lane][30:0]>=31'h42fc0000 ? 32'b0 : raw_exp[lane]);
 end
 always_comb begin
   bad_descriptor=0;bad_input=0;bad_max=0;bad_arithmetic=0;
   for(integer lane=0;lane<16;lane++) begin
     if(!finite_normal_zero(tile_max_bits[lane*32+:32]) ||
        (!tile_max_valid[lane] && tile_max_bits[lane*32+:31]!=0)) bad_descriptor=1;
     if(!finite_normal_zero(in_bits[lane*32+:32])) bad_input=1;
     if(observed_valid[lane]!=declared_valid[lane] ||
        (declared_valid[lane] && !equal_value(observed_max[lane],declared_max[lane]))) bad_max=1;
     if(!finite_normal_zero(delta[lane]) || !finite_normal_zero(base2[lane]) ||
        (!delta[lane][31] && delta[lane][30:0]!=0) ||
        (!base2[lane][31] && base2[lane][30:0]!=0) ||
        !finite_normal_zero(exp_value[lane]) || exp_value[lane][31] ||
        greater(exp_value[lane],32'h3f800000) ||
        !finite_normal_zero(sum[lane]) || sum[lane][31]) bad_arithmetic=1;
   end
 end
 // State occupancy differs from useful arithmetic issue rate.
 always_comb begin
   perf_class=3'd0; perf_arith_active=1'b0;
   if(!reset) begin
     case(state)
       IDLE: perf_class=begin_valid && begin_ready ? 3'd1 : 3'd0;
       CAPTURE: perf_class=in_valid ? 3'd1 : 3'd2;
       VALIDATE: perf_class=3'd5;
       INIT, ACCUM: begin
         perf_arith_active=1'b1;
         perf_class=(phase==0 || phase==DELTA_PHASE || phase==BASE2_PHASE ||
           phase==EXP_PHASE || phase==SUM_PHASE || phase==COMMIT_PHASE) ? 3'd1 : 3'd3;
       end
       EMIT: perf_class=out_ready ? 3'd1 : 3'd4;
       default: perf_class=3'd6;
     endcase
   end
 end
 always_ff @(posedge clk) begin
   if(reset) begin
     state<=IDLE;index<=0;phase<=0;tile_done<=0;protocol_error<=0;
     history_valid<=0;old_valid<=0;declared_valid<=0;observed_valid<=0;next_valid<=0;
     for(integer lane=0;lane<16;lane++) begin
       history_max[lane]<=0;history_den[lane]<=0;old_max[lane]<=0;old_den[lane]<=0;
       declared_max[lane]<=0;observed_max[lane]<=0;next_max[lane]<=0;alpha[lane]<=0;den[lane]<=0;
     end
   end else begin
     tile_done<=0;
     if(begin_valid && begin_ready) begin
       if(bad_descriptor) begin state<=FAULT;protocol_error<=1;end
       else begin
         state<=CAPTURE;index<=0;observed_valid<=0;declared_valid<=tile_max_valid;
         old_valid<=fresh ? 16'b0 : history_valid;
         next_valid<=tile_max_valid | (fresh ? 16'b0 : history_valid);
         for(integer lane=0;lane<16;lane++) begin
           declared_max[lane]<=tile_max_bits[lane*32+:32];observed_max[lane]<=0;
           old_max[lane]<=fresh ? 32'b0 : history_max[lane];
           old_den[lane]<=fresh ? 32'b0 : history_den[lane];
           if(!fresh && history_valid[lane] &&
             (!tile_max_valid[lane] || greater(history_max[lane],tile_max_bits[lane*32+:32])))
             next_max[lane]<=history_max[lane];
           else next_max[lane]<=tile_max_valid[lane] ? tile_max_bits[lane*32+:32] : 32'b0;
         end
       end
     end
     if(in_valid && in_ready) begin
       if(in_index!=index || bad_input) begin state<=FAULT;protocol_error<=1;end
       else begin
         scores[index]<=in_bits;keeps[index]<=in_keep;
         for(integer lane=0;lane<16;lane++) if(in_keep[lane]) begin
           if(!observed_valid[lane] || greater(in_bits[lane*32+:32],observed_max[lane]))
             observed_max[lane]<=in_bits[lane*32+:32];
           observed_valid[lane]<=1;
         end
         if(index==15) begin state<=VALIDATE;index<=0;end else index<=index+1'b1;
       end
     end
     if(state==VALIDATE) begin
       if(bad_max) begin state<=FAULT;protocol_error<=1;end else state<=INIT;
     end
     if(state==INIT || state==ACCUM) begin
       // Operands, index and state remain stable until commit. No overlap is
       // allowed across dependent denominator updates; operation order is unchanged.
       if(phase<COMMIT_PHASE) begin
         for(integer lane=0;lane<16;lane++) begin
           case(phase)
             DELTA_PHASE: delta[lane]<=raw_delta[lane];
             BASE2_PHASE: base2[lane]<=raw_base2[lane];
             EXP_PHASE: exp_value[lane]<=selected_exp[lane];
             SUM_PHASE: sum[lane]<=raw_sum[lane];
             default: ;
           endcase
         end
         phase<=phase+1'b1;
       end else begin
       phase<=0;
       if(bad_arithmetic) begin state<=FAULT;protocol_error<=1;end
       else begin
         for(integer lane=0;lane<16;lane++) begin
           den[lane]<=sum[lane];
           if(state==INIT) alpha[lane]<=old_valid[lane] ? exp_value[lane] : 32'b0;
           else weights[index][lane*32+:32]<=keeps[index][lane] ? exp_value[lane] : 32'b0;
         end
         if(state==INIT) begin state<=ACCUM;index<=0;end
         else if(index==15) begin state<=EMIT;index<=0;end
         else index<=index+1'b1;
       end
     end
     end
     if(out_valid && out_ready) begin
       if(index==15) begin
         state<=IDLE;tile_done<=1;history_valid<=next_valid;
         for(integer lane=0;lane<16;lane++) begin history_max[lane]<=next_max[lane];history_den[lane]<=den[lane];end
       end else index<=index+1'b1;
     end
   end
 end
endmodule
