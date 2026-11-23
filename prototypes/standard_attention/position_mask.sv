// Standalone combinational mask prototype; NOT connected to production FSA.
// One query position and a 16-key tile. Extended arithmetic prevents wraparound.
module position_mask (
 input logic causal,
 input logic query_valid,
 input logic [31:0] query_position,
 input logic [31:0] key_base,
 input logic [31:0] kv_length,
 output logic [15:0] keep
);
 for (genvar i=0; i<16; i++) begin: lane
   wire [32:0] key_position = {1'b0,key_base} + 33'(i);
   assign keep[i] = query_valid &&
       key_position < {1'b0,kv_length} &&
       (!causal || key_position <= {1'b0,query_position});
 end
endmodule
