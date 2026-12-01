// Buffered score finalization prototype. Natural-softmax scale 1/sqrt(d),
// NOT log2(e)/sqrt(d). Query is lane, key is beat. No exp/softmax here.
// Finite normal/zero input only; conservative underflow guard documented below.
module score_finalize (
 input logic clk, reset,
 input logic begin_valid, output logic begin_ready,
 input logic [7:0] head_dim,
 input logic causal,
 input logic [31:0] query_base, key_base, query_end, kv_length,
 input logic in_valid, output logic in_ready,
 input logic [511:0] in_bits, input logic [3:0] in_index,
 output logic out_valid, input logic out_ready,
 output logic [511:0] out_bits, output logic [15:0] out_keep,
 output logic [3:0] out_index,
 output logic [511:0] max_bits, output logic [15:0] max_valid,
 output logic tile_done, output logic protocol_error,
 // Read-only stage observation; see docs/research/device-stage-events.md.
 output logic [2:0] perf_class, output logic perf_arith_active
);
 typedef enum logic [2:0] {IDLE, CAPTURE, MULTIPLY, COMMIT, PREFETCH, EMIT, FAULT} state_t;
 state_t state;
 logic causal_reg;
 logic [31:0] qb,kb,qe,kl,scale;
 logic [7:0] minimum_exponent;
 logic [3:0] capture_index,emit_index;
 logic [511:0] scores[0:15];
 logic [15:0] keeps[0:15];
 logic [511:0] output_bits;
 logic [15:0] output_keep;
 logic [31:0] maxima[0:15];
 logic [15:0] seen;
 logic [31:0] scaled[0:15], scaled_hold[0:15];
 logic [511:0] operands;
 logic [1:0] arithmetic_age;
 logic [15:0] keep;
 logic bad_input,bad_result;
 logic [32:0] key_position;
 assign key_position={1'b0,kb}+{29'b0,capture_index};
 assign begin_ready=!reset && state==IDLE;
 assign in_ready=!reset && state==CAPTURE;
 assign out_valid=!reset && state==EMIT;
 assign out_index=emit_index;
 assign out_bits=output_bits;
 assign out_keep=output_keep;
 assign max_valid=seen;
 // Finite IEEE FP32 numerical comparison. Treat either signed zero as equal.
 function automatic logic greater(input logic [31:0] a,b);
   if(a[30:0]==0 && b[30:0]==0) greater=0;
   else if(a[31]!=b[31]) greater=!a[31];
   else if(a[31]) greater=a[30:0]<b[30:0];
   else greater=a[30:0]>b[30:0];
 endfunction
 for(genvar lane=0;lane<16;lane++) begin: arithmetic
   logic [32:0] query_position;
   assign query_position={1'b0,qb}+33'(lane);
   assign keep[lane]=query_position<{1'b0,qe} && key_position<{1'b0,kl}
                     && (!causal_reg || key_position<=query_position);
   // Unified controller elaboration supplies this uniquely named wrapper;
   // standalone tests retain their original generated FMA module.
`ifdef FSA_INTEGRATED_FINALIZE
   ScoreScaleFMA multiplier(.clock(clk),
`else
   FMA multiplier(.clock(clk),.reset(reset),
`endif
     .io_a(operands[lane*32+:32]),
     .io_b(scale),.io_c(32'b0),.io_out(scaled[lane]));
   assign max_bits[lane*32+:32]=maxima[lane];
 end
 always_comb begin
   bad_input=0;bad_result=0;
   for(integer lane=0;lane<16;lane++) begin
     // Reject NaN/Inf, subnormals, and conservative tiny normal range that
     // could underflow this scale. This avoids silent EasyFloat FTZ behavior.
     if(in_bits[lane*32+23+:8]==8'hff) bad_input=1;
     if(in_bits[lane*32+:31]!=0 &&
        in_bits[lane*32+23+:8]<=minimum_exponent) bad_input=1;
     if(scaled_hold[lane][30:23]==8'hff ||
        (scaled_hold[lane][30:23]==0 && scaled_hold[lane][22:0]!=0)) bad_result=1;
   end
 end
 // Observation only: no perf signal feeds control or datapath.
 always_comb begin
   perf_class=3'd0; perf_arith_active=1'b0;
   if(!reset) begin
     case(state)
       IDLE: perf_class=begin_valid && begin_ready ? 3'd1 : 3'd0;
       CAPTURE: perf_class=in_valid ? 3'd1 : 3'd2;
       MULTIPLY: begin
         perf_arith_active=1'b1;
         perf_class=arithmetic_age<2 ? 3'd3 : 3'd1;
       end
       COMMIT, PREFETCH: perf_class=3'd5;
       EMIT: perf_class=out_ready ? 3'd1 : 3'd4;
       default: perf_class=3'd6;
     endcase
   end
 end
 always_ff @(posedge clk) begin
   if(reset) begin
     state<=IDLE; arithmetic_age<=0;operands<=0;protocol_error<=0; tile_done<=0; seen<=0;
     capture_index<=0; emit_index<=0;
     qb<=0;kb<=0;qe<=0;kl<=0;scale<=0;causal_reg<=0;minimum_exponent<=0;
     for(integer lane=0;lane<16;lane++) maxima[lane]<=0;
   end else begin
     tile_done<=0;
     if(begin_valid && begin_ready) begin
       if((head_dim!=16 && head_dim!=64 && head_dim!=128) ||
          query_base>query_end || query_base>32'hfffffff0 || key_base>32'hfffffff0) begin
         state<=FAULT; protocol_error<=1;
       end else begin
         state<=CAPTURE; capture_index<=0;emit_index<=0;seen<=0;
         qb<=query_base;kb<=key_base;qe<=query_end;kl<=kv_length;causal_reg<=causal;
         case(head_dim)
           16: begin scale<=32'h3e800000;minimum_exponent<=2;end
           64: begin scale<=32'h3e000000;minimum_exponent<=3;end
           default: begin scale<=32'h3db504f3;minimum_exponent<=4;end
         endcase
         for(integer lane=0;lane<16;lane++) maxima[lane]<=0;
       end
     end
     if(in_valid && in_ready) begin
       if(in_index!=capture_index || bad_input) begin
         state<=FAULT;protocol_error<=1;
       end else begin
         operands<=in_bits;arithmetic_age<=0;state<=MULTIPLY;
       end
     end
     if(state==MULTIPLY) begin
       if(arithmetic_age<2) arithmetic_age<=arithmetic_age+1'b1;
       else begin
         for(integer lane=0;lane<16;lane++) scaled_hold[lane]<=scaled[lane];
         state<=COMMIT;
       end
     end
     if(state==COMMIT) begin
       if(bad_result) begin state<=FAULT;protocol_error<=1;end
       else begin
         keeps[capture_index]<=keep;
         for(integer lane=0;lane<16;lane++) begin
           scores[capture_index][lane*32+:32]<=keep[lane]?scaled_hold[lane]:32'b0;
           if(keep[lane]) begin
             if(!seen[lane] || greater(scaled_hold[lane],maxima[lane])) maxima[lane]<=scaled_hold[lane];
             seen[lane]<=1;
           end
         end
         if(capture_index==15) state<=PREFETCH;
         else begin capture_index<=capture_index+1'b1;state<=CAPTURE;end
       end
     end
     // Cut asynchronous score-memory selection from downstream validation.
     // Payload is owned only in EMIT; reset need not clear these data registers.
     // Each beat spends one cycle here, then stays stable through backpressure.
     if(state==PREFETCH) begin
       output_bits<=scores[emit_index];output_keep<=keeps[emit_index];
       state<=EMIT;
     end
     if(out_valid && out_ready) begin
       if(emit_index==15) begin state<=IDLE;tile_done<=1;end
       else begin emit_index<=emit_index+1'b1;state<=PREFETCH;end
     end
   end
 end
endmodule
