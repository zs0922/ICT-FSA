// Test-only wrapper, not production hardware.
module board_guard_test_shell (
 input logic clk,reset,
 input logic [7:0] head_dim,value_dim,
 input logic last_tile,
 input logic [63:0] qk_address,value_address,output_address,
 output logic invalid_zero,invalid_offset,invalid_empty,
 output logic flush,ready
);
 attention_board_guard zero_base(.descriptor_invalid(invalid_zero),.*);
 attention_board_guard #(.PHYSICAL_BASE(64'h1000),.PHYSICAL_LIMIT(64'h10000)) offset_base(
   .descriptor_invalid(invalid_offset),.*);
 attention_board_guard #(.PHYSICAL_BASE(64'h1000),.PHYSICAL_LIMIT(64'h1000)) empty_window(
   .descriptor_invalid(invalid_empty),.*);
 attention_startup_guard startup(.*);
endmodule
