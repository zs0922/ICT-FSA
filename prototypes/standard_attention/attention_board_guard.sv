// Fixed physical-memory admission guard, independent of caller metadata.
// It must be evaluated on a descriptor before any memory side effect or
// narrowing to the board's physical address width. It is NOT a bus VALID gate.
// Existing descriptor checks still enforce the caller's allocation aperture;
// accepting both guards admits only their intersection.
module attention_board_guard #(
 parameter logic [63:0] PHYSICAL_BASE = 64'h0000000000000000,
 parameter logic [63:0] PHYSICAL_LIMIT = 64'h0000000010000000
)(
 input logic [7:0] head_dim, value_dim,
 input logic last_tile,
 input logic [63:0] qk_address, value_address, output_address,
 output logic descriptor_invalid
);
 // Exclusive ends stay 65-bit through comparison. An end of 2^64 cannot
 // fit any representable exclusive PHYSICAL_LIMIT, and is rejected.
 wire [64:0] qk_end={1'b0,qk_address}+({57'd0,head_dim}<<6);
 wire [64:0] value_end={1'b0,value_address}+({57'd0,value_dim}<<6);
 wire [64:0] output_end={1'b0,output_address}+({57'd0,value_dim}<<6);
 wire supported_head=head_dim==8'd16 || head_dim==8'd64 || head_dim==8'd128;
 wire supported_value=value_dim==8'd16 || value_dim==8'd64 || value_dim==8'd128;
 wire qk_below_base,value_below_base,output_below_base;
 generate
   if(PHYSICAL_BASE==64'd0) begin: zero_based
     assign qk_below_base=1'b0;
     assign value_below_base=1'b0;
     assign output_below_base=1'b0;
   end else begin: nonzero_based
     assign qk_below_base=qk_address<PHYSICAL_BASE;
     assign value_below_base=value_address<PHYSICAL_BASE;
     assign output_below_base=output_address<PHYSICAL_BASE;
   end
 endgenerate
 wire qk_invalid=qk_address[4:0]!=0 || qk_end[64] ||
   qk_below_base || qk_end>{1'b0,PHYSICAL_LIMIT};
 wire value_invalid=value_address[4:0]!=0 || value_end[64] ||
   value_below_base || value_end>{1'b0,PHYSICAL_LIMIT};
 wire output_invalid=last_tile && (output_address[4:0]!=0 || output_end[64] ||
   output_below_base || output_end>{1'b0,PHYSICAL_LIMIT});
 assign descriptor_invalid=PHYSICAL_BASE>=PHYSICAL_LIMIT ||
   !supported_head || !supported_value || qk_invalid || value_invalid || output_invalid;
endmodule
