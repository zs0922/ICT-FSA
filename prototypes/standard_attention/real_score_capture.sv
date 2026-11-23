// Standalone capture integration: real EasyFloat IEEE FP32 FMA(a,1,b).
// One elastic result register per lane; reset flushes all pending results.
module real_score_capture (
 input logic clk, reset,
 input logic begin_valid,
 output logic begin_ready,
 input logic [3:0] slices,
 input logic reserve_valid,
 output logic reserve_ready,
 input logic capture_valid,
 input logic [511:0] capture_bits,
 input logic [15:0] request_enable, response_enable,
 output logic [15:0] accepted_add,
 output logic out_valid,
 input logic out_ready,
 output logic [511:0] out_bits,
 output logic [3:0] out_index,
 output logic protocol_error
);
 logic [15:0] add_valid, add_ready, sum_valid, sum_ready;
 logic [511:0] add_a, add_b, sum_bits;
 score_capture capture(.*);
 for(genvar i=0;i<16;i++) begin: arithmetic
   logic full;
   logic [31:0] result, held;
   FMA adder(.clock(clk), .reset(reset), .io_a(add_a[32*i+:32]), .io_b(32'h3f800000),
             .io_c(add_b[32*i+:32]), .io_out(result));
   assign add_ready[i] = !reset && request_enable[i] && (!full || (sum_ready[i] && response_enable[i]));
   assign accepted_add[i] = add_valid[i] && add_ready[i];
   assign sum_valid[i] = full && response_enable[i] && !reset;
   assign sum_bits[32*i+:32] = held;
   always_ff @(posedge clk) begin
     if(reset) full <= 0;
     else begin
       if(sum_valid[i] && sum_ready[i]) full <= 0;
       if(accepted_add[i]) begin held <= result; full <= 1; end
     end
   end
 end
endmodule
