// Lane=query, beat=key mask for the raw-score capture layout.
// Descriptor ownership/latching remains the caller's responsibility.
module score_lane_mask (
 input logic causal,
 input logic [31:0] query_base, key_position,
 input logic [31:0] query_end, kv_length,
 output logic [15:0] keep
);
 for(genvar lane=0;lane<16;lane++) begin: lanes
  wire [32:0] query_position={1'b0,query_base}+33'(lane);
  assign keep[lane]=query_position < {1'b0,query_end} &&
    key_position < kv_length &&
    (!causal || {1'b0,key_position} <= query_position);
 end
endmodule
