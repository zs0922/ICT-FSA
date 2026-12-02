// ISOLATED EXPERIMENT: not packaged or integrated.
// Standalone online-softmax numerator state: n' = alpha*n + sum_key(p*V).
// Query is lane, value feature is output beat. Does NOT divide by denominator.
// All numerical work completes in shadow before output; history commits only
// when the last output is accepted, by exchanging bank roles. No partial tile
// can modify the active history bank; there is no parallel whole-tile copy.
module pv_accumulate_interleaved #(parameter integer CONTEXTS=4) (
 input logic clk,reset,
 input logic begin_valid, output logic begin_ready,
 input logic [7:0] value_dim, input logic fresh,
 input logic [511:0] alpha_bits, input logic [15:0] row_valid,
 input logic weight_valid, output logic weight_ready,
 input logic [511:0] weight_bits, input logic [15:0] weight_keep,
 input logic [3:0] weight_index,
 input logic value_valid, output logic value_ready,
 input logic [511:0] value_bits, input logic [7:0] value_index,
 output logic out_valid, input logic out_ready,
 output logic [511:0] out_bits, output logic [7:0] out_index,
 output logic tile_done,protocol_error,
 output logic [2:0] perf_class, output logic perf_arith_active,
 output logic perf_mac_issue, output logic [4:0] perf_mac_lanes
);
 typedef enum logic [2:0] {IDLE,WEIGHTS,VALUES,SCALE,ACCUM,EMIT,FAULT,PREFETCH} state_t;
 state_t state;
 // Experimental independent feature contexts. Arithmetic implementation unchanged.
 logic [511:0] values[0:CONTEXTS-1], accumulators[0:CONTEXTS-1];
 integer ops[0:CONTEXTS-1];
 logic [CONTEXTS-1:0] pending;
 integer loaded,group_base,cursor,selected;
 logic issue,all_done;
 logic [3:0] tag_valid;
 integer tags[0:3];
 integer tag_ops[0:3];
 initial assert(CONTEXTS==1 || CONTEXTS==4);
 always_comb begin
   selected=0;issue=0;all_done=1;
   for(integer i=0;i<CONTEXTS;i++) begin
     if(ops[i]<17 || pending[i]) all_done=0;
   end
   for(integer i=CONTEXTS-1;i>=0;i--) begin
     if(ops[(cursor+i)%CONTEXTS]<17 && !pending[(cursor+i)%CONTEXTS]) begin
       selected=(cursor+i)%CONTEXTS;issue=(state==ACCUM);
     end
   end
 end
 logic [511:0] bank0[0:127],bank1[0:127],weights[0:15];
 // history_bank selects the committed bank; the other bank is the work tile.
 // Payload banks are unreset. Fresh/valid metadata prevents stale reads.
 logic history_bank;
 logic [15:0] keeps[0:15];
 logic [511:0] alpha,v,acc;
 // Unreset payload; PREFETCH must load it before EMIT asserts validity.
 logic [511:0] output_bits;
 logic [15:0] rows,history_rows;
 logic fresh_reg,history_present;
 logic [7:0] dim,history_dim,feature,emit_index;
 logic [3:0] w_index,key_index;
 logic [31:0] operand_a[0:15],operand_b[0:15],operand_c[0:15],result[0:15];
 logic [31:0] fma_a[0:15],fma_b[0:15],fma_c[0:15],raw_result[0:15];
 logic [15:0] underflow,raw_underflow;
 logic bad_begin,bad_weight,bad_value,bad_result;
 function automatic logic valid_number(input logic [31:0] x);
   valid_number=(x[30:23]!=8'hff) && (x[30:23]!=0 || x[22:0]==0);
 endfunction
 function automatic logic unit_number(input logic [31:0] x);
   unit_number=valid_number(x) && (x[30:0]==0 || (!x[31] && x<=32'h3f800000));
 endfunction
 assign begin_ready=!reset && state==IDLE;
 assign weight_ready=!reset && state==WEIGHTS;
 assign value_ready=!reset && state==VALUES;
 assign out_valid=!reset && state==EMIT;
 assign out_bits=output_bits;
 assign out_index=emit_index;
 for(genvar lane=0;lane<16;lane++) begin: arithmetic
   always_comb begin
     operand_a[lane]=0;operand_b[lane]=0;operand_c[lane]=0;
     if(rows[lane] && issue) begin
       if(state==ACCUM && ops[selected]==0) begin
         // Bypass history entirely for zero alpha or fresh context.
         if(!fresh_reg && alpha[lane*32+:31]!=0) begin
           operand_a[lane]=history_bank ? bank1[group_base+selected][lane*32+:32] :
                                         bank0[group_base+selected][lane*32+:32];
           operand_b[lane]=alpha[lane*32+:32];
         end
       end else if(state==ACCUM) begin
         operand_c[lane]=accumulators[selected][lane*32+:32];
         if(keeps[ops[selected]-1][lane]) begin
           operand_a[lane]=weights[ops[selected]-1][lane*32+:32];
           operand_b[lane]=values[selected][(ops[selected]-1)*32+:32];
         end
       end
     end
   end
   PVArithmetic fma(
     .clock(clk),
`ifndef FSA_INTEGRATED_PV
     .reset(reset),
`endif
     .io_a(fma_a[lane]),
     .io_b(fma_b[lane]),.io_c(fma_c[lane]),.io_out(raw_result[lane]),
     .underflow(raw_underflow[lane]));
 end
 always_comb begin
   bad_begin=(value_dim!=16 && value_dim!=64 && value_dim!=128) ||
     (!fresh && (!history_present || value_dim!=history_dim || (history_rows & ~row_valid)!=0));
   bad_weight=weight_index!=w_index || (weight_keep & ~rows)!=0;
   bad_value={24'd0,value_index}!=(group_base+loaded);
   bad_result=0;
   for(integer lane=0;lane<16;lane++) begin
     if(!unit_number(alpha_bits[lane*32+:32]) ||
        ((fresh || !history_rows[lane] || !row_valid[lane]) && alpha_bits[lane*32+:31]!=0)) bad_begin=1;
     if(!unit_number(weight_bits[lane*32+:32])) bad_weight=1;
     if(!valid_number(value_bits[lane*32+:32])) bad_value=1;
     // Explicit intermediate-result FTZ: EasyFloat has already flushed a
     // tiny nonzero FMA result to signed zero. This is legal for PV; reject
     // nonfinite/subnormal outputs, not a valid zero with underflow indication.
     if(!valid_number(result[lane])) bad_result=1;
   end
 end
 // Experimental telemetry is not the production MET1 phase taxonomy.
 always_comb begin
   perf_class=0;perf_arith_active=(state==ACCUM);perf_mac_issue=0;perf_mac_lanes=0;
   if(state==ACCUM) begin
     perf_class=issue ? 3'd1 : 3'd3;
     if(issue && ops[selected]>0) begin
       perf_mac_issue=1;
       for(integer lane=0;lane<16;lane++)
         perf_mac_lanes=perf_mac_lanes+{4'd0,(rows[lane] && keeps[ops[selected]-1][lane])};
     end
   end
 end
 always_ff @(posedge clk) begin
   if(reset) begin
     state<=IDLE;tag_valid<=0;pending<=0;loaded<=0;group_base<=0;cursor<=0;
     for(integer i=0;i<CONTEXTS;i++) ops[i]<=0;tile_done<=0;protocol_error<=0;
     history_present<=0;history_rows<=0;history_dim<=0;history_bank<=0;
     rows<=0;dim<=0;feature<=0;emit_index<=0;w_index<=0;key_index<=0;
     alpha<=0;v<=0;acc<=0;fresh_reg<=0;
   end else begin
     tile_done<=0;
     tag_valid <= {tag_valid[2:0],issue};
     for(integer i=1;i<4;i++) begin tags[i]<=tags[i-1];tag_ops[i]<=tag_ops[i-1];end
     if(issue) begin
       tags[0]<=selected;tag_ops[0]<=ops[selected];pending[selected]<=1;
       cursor<=(selected+1)%CONTEXTS;
       for(integer lane=0;lane<16;lane++) begin
         fma_a[lane]<=operand_a[lane];fma_b[lane]<=operand_b[lane];fma_c[lane]<=operand_c[lane];
       end
     end
     if(tag_valid[2]) begin
       for(integer lane=0;lane<16;lane++) result[lane]<=raw_result[lane];
       underflow<=raw_underflow;
     end
     if(tag_valid[3] && state==ACCUM) begin
       if(!bad_result) begin
         pending[tags[3]]<=0;ops[tags[3]]<=tag_ops[3]+1;
         for(integer lane=0;lane<16;lane++) accumulators[tags[3]][lane*32+:32]<=result[lane];
         if(tag_ops[3]==16) begin
           for(integer lane=0;lane<16;lane++) begin
             if(history_bank) bank0[group_base+tags[3]][lane*32+:32]<=result[lane];
             else bank1[group_base+tags[3]][lane*32+:32]<=result[lane];
           end
         end
       end
     end
     case(state)
       IDLE: if(begin_valid && begin_ready) begin
         if(bad_begin) begin state<=FAULT;protocol_error<=1;end
         else begin
           state<=WEIGHTS;alpha<=alpha_bits;rows<=row_valid;dim<=value_dim;
           fresh_reg<=fresh;w_index<=0;feature<=0;emit_index<=0;group_base<=0;loaded<=0;cursor<=0;
           pending<=0;tag_valid<=0;for(integer i=0;i<CONTEXTS;i++) ops[i]<=0;
         end
       end
       WEIGHTS: if(weight_valid && weight_ready) begin
         if(bad_weight) begin state<=FAULT;protocol_error<=1;end
         else begin
           weights[w_index]<=weight_bits;keeps[w_index]<=weight_keep;
           if(w_index==15) state<=VALUES;
           else w_index<=w_index+1'b1;
         end
       end
       VALUES: if(value_valid && value_ready) begin
         if(bad_value) begin state<=FAULT;protocol_error<=1;end
         else begin
           values[loaded]<=value_bits;
           if(loaded==CONTEXTS-1) begin state<=ACCUM;loaded<=0;end
           else loaded<=loaded+1;
         end
       end
       ACCUM: begin
         if(all_done && tag_valid==0) begin
           if(group_base+CONTEXTS=={24'd0,dim}) begin state<=PREFETCH;emit_index<=0;end
           else begin
             group_base<=group_base+CONTEXTS;loaded<=0;cursor<=0;state<=VALUES;
             for(integer i=0;i<CONTEXTS;i++) ops[i]<=0;
           end
         end
       end
       PREFETCH: begin
         output_bits<=history_bank ? bank0[emit_index[6:0]] : bank1[emit_index[6:0]];
         state<=EMIT;
       end
       EMIT: if(out_valid && out_ready) begin
         if(emit_index==dim-1'b1) begin
           history_bank<=!history_bank;
           history_present<=1;history_dim<=dim;history_rows<=rows;
           state<=IDLE;tile_done<=1;
         end else begin emit_index<=emit_index+1'b1;state<=PREFETCH;end
       end
       default: state<=FAULT;
     endcase
     // Fault wins over normal state advancement. No output from a partial group.
     if(tag_valid[3] && state==ACCUM && bad_result) begin state<=FAULT;protocol_error<=1;end
   end
 end
endmodule
