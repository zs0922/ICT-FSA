// Isolated 256-bit AXI read candidate matching NM37 DMA beat width.
// No production crossbar, arbitration, ID routing, or DMA sharing is implied.
// Packed V layout [feature][16 FP32 keys], one complete tile buffered first.
// Bus reset must quiesce the fabric. Compute failure does NOT cancel issued AR:
// the independent reader keeps ARVALID and completes the already-started bounded
// tile (including later bursts), then waits with its output blocked by the fault.
module memory_controller_attention (
 input logic clk, reset, flush,
 input logic cmd_valid, cmd_dot,
 input logic [8:0] cmd_addr,
 output logic cmd_ready,
 input logic write_valid,
 input logic [8:0] write_addr,
 input logic [15:0] write_data [0:15],
 output logic write_ready,
 output logic ctrl_busy, busy,
 output logic read_valid,
 output logic [8:0] read_addr,
 output logic [15:0] read_data [0:15],
 output logic [15:0] pe_valid,
 output logic [8:0] pe_ctrl [0:15],
 output logic [15:0] pe_data [0:15],
 input logic fresh,
 input logic begin_valid,
 output logic begin_ready,
 input logic [7:0] head_dim,
 input logic causal,
 input logic [31:0] query_base, key_base, query_end, kv_length,
 input logic reserve_valid,
 output logic reserve_ready,
 output logic [15:0] aligned_valid, raw_valid,
 output logic [511:0] aligned_bits, raw_bits,
 input logic [15:0] request_enable, response_enable,
 output logic [15:0] accepted_add,
 output logic out_valid,
 input logic out_ready,
 output logic [511:0] out_bits,
 output logic [7:0] out_index,
 output logic [15:0] out_keep,
 output logic [511:0] max_bits,
 output logic [15:0] max_valid,
 output logic tile_done,
 output logic protocol_error,
 output logic [511:0] alpha_bits, denominator_bits,
 // Observability only: scores accepted by the online statistics stage.
 output logic score_valid, score_ready,
 output logic [511:0] score_bits, tile_max_bits,
 output logic [15:0] score_keep, tile_max_valid,
 output logic [3:0] score_index,
 input logic [7:0] value_dim, input logic last_tile,
 // V stream is observability only: data comes exclusively from the reader.
 output logic value_valid, value_ready,
 output logic [511:0] value_bits, output logic [7:0] value_index,
 input logic [63:0] value_address,
 output logic ar_valid, input logic ar_ready,
 output logic [63:0] ar_address, output logic [7:0] ar_len,
 output logic [2:0] ar_size, output logic [1:0] ar_burst,
 input logic r_valid, output logic r_ready,
 input logic [255:0] r_data, input logic [1:0] r_resp, input logic r_last,
 output logic weight_valid, weight_ready,
 output logic [511:0] weight_bits, output logic [3:0] weight_index,
 output logic [15:0] weight_keep,
 output logic numerator_valid,numerator_ready,
 output logic [511:0] numerator_bits, output logic [7:0] numerator_index,
 output logic [11:0] perf_stage, output logic [3:0] perf_arith_active,
 output logic perf_mac_issue, output logic [4:0] perf_mac_lanes
);
 logic active,compute_complete,fetch_complete,fetch_started;
 logic [63:0] address_reg;
 logic [7:0] value_dim_reg;
 logic compute_busy,compute_error,compute_begin_ready,compute_done;
 logic compute_cmd_ready,compute_write_ready,compute_reserve_ready,compute_value_ready;
 logic compute_out_valid;
 logic fetch_start_ready,fetch_busy,fetch_done,fetch_error,fetch_out_valid;
 logic [6:0] fetch_index;
 wire gate=!reset && !flush && !protocol_error;
 wire start_fire=begin_valid && begin_ready;
 // Let compute descriptor validation settle before authorizing any memory read.
 wire fetch_start=gate && active && !fetch_started && compute_busy;
 // Unified elaboration folds these constant child outputs out of its ports.
 // This wrapper is deliberately fixed to the NM37 256-bit INCR interface.
 assign ar_size=3'd5;
 assign ar_burst=2'd1;
 assign protocol_error=compute_error || fetch_error;
 assign busy=active || compute_busy || fetch_busy || protocol_error;
 assign begin_ready=gate && !busy && compute_begin_ready && fetch_start_ready;
 assign cmd_ready=gate && active && fetch_started && compute_cmd_ready;
 assign reserve_ready=gate && active && fetch_started && compute_reserve_ready;
 assign write_ready=gate && !busy && compute_write_ready;
 assign value_valid=gate && active && fetch_out_valid;
 assign value_ready=gate && active && compute_value_ready;
 assign value_index={1'b0,fetch_index};
 assign out_valid=gate && active && compute_out_valid;
 always_ff @(posedge clk) begin
   if(reset) begin
     active<=0;compute_complete<=0;fetch_complete<=0;tile_done<=0;
     fetch_started<=0;address_reg<=0;value_dim_reg<=0;
   end else begin
     tile_done<=0;
     if(start_fire) begin
       active<=1;compute_complete<=0;fetch_complete<=0;fetch_started<=0;
       address_reg<=value_address;value_dim_reg<=value_dim;
     end
     if(fetch_start && fetch_start_ready) fetch_started<=1;
     if(active && compute_done) compute_complete<=1;
     if(active && fetch_done) fetch_complete<=1;
     if(gate && active && (compute_complete || compute_done) && (fetch_complete || fetch_done)) begin
       active<=0;tile_done<=1;
     end
   end
 end
 controller_attention compute(
   .perf_stage(perf_stage),.perf_arith_active(perf_arith_active),
   .perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),
   .begin_valid(start_fire),.begin_ready(compute_begin_ready),
   .cmd_valid(cmd_valid && gate && active && fetch_started),.cmd_ready(compute_cmd_ready),
   .write_valid(write_valid && gate && !busy),.write_ready(compute_write_ready),
   .reserve_valid(reserve_valid && gate && active && fetch_started),.reserve_ready(compute_reserve_ready),
   .busy(compute_busy),.protocol_error(compute_error),.tile_done(compute_done),
   .value_ready(compute_value_ready),
   .out_valid(compute_out_valid),.out_ready(out_ready && gate && active),.*);
 AttentionValueFetch fetch(
   .clock(clk),.reset(reset),
   .io_start_valid(fetch_start),.io_start_ready(fetch_start_ready),
   .io_start_bits_address(address_reg),.io_start_bits_valueDim(value_dim_reg),
   .io_ar_valid(ar_valid),.io_ar_ready(ar_ready),.io_ar_bits_address(ar_address),
   .io_ar_bits_len(ar_len),
   .io_r_valid(r_valid),.io_r_ready(r_ready),.io_r_bits_data(r_data),
   .io_r_bits_resp(r_resp),.io_r_bits_last(r_last),
   .io_out_valid(fetch_out_valid),.io_out_ready(value_ready),
   .io_out_bits_data(value_bits),.io_out_bits_index(fetch_index),
   .io_busy(fetch_busy),.io_done(fetch_done),.io_error(fetch_error));
endmodule
