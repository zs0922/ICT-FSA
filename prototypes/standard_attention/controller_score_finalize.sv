// Integrated prototype: production controller/SRAM/mesh -> ordered FP32
// sliced dots -> one scale -> absolute-position mask -> per-query tile maximum.
// Reset AND 96 invalid flush cycles are mandatory before starting; flush is not
// a runtime pause or cancellation. Faults require reset plus that same drain.
module controller_score_finalize (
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
 output logic [3:0] out_index,
 output logic [15:0] out_keep,
 output logic [511:0] max_bits,
 output logic [15:0] max_valid,
 output logic tile_done,
 output logic protocol_error,
 output logic [2:0] perf_class, output logic perf_arith_active
);
 logic task_active;
 logic capture_busy, capture_begin_ready, final_begin_ready;
 logic capture_cmd_ready, capture_write_ready, capture_reserve_ready;
 logic capture_error, final_error;
 logic capture_out_valid, capture_out_ready, final_in_ready;
 logic [511:0] capture_out_bits;
 logic [3:0] capture_out_index;
 logic final_out_valid, final_done;
 wire gate = !reset && !flush && !protocol_error;
 // Invalid dimensions must still handshake so finalizer can report a fault.
 // Give capture a safe descriptor in that case; aggregate fault blocks all
 // commands before any computation can start. Valid dimensions derive slices.
 wire supported_dim = head_dim == 16 || head_dim == 64 || head_dim == 128;
 wire [3:0] slices = supported_dim ? head_dim[7:4] : 4'd1;
 wire begin_fire = begin_valid && begin_ready;
 assign protocol_error = capture_error || final_error;
 // Keep task ownership beyond the raw score capture's final handshake: it
 // releases its last beat INTO finalizer while the public result is still pending.
 assign busy = task_active || capture_busy || protocol_error;
 assign begin_ready = gate && !busy && capture_begin_ready && final_begin_ready;
 assign cmd_ready = gate && task_active && capture_cmd_ready;
 assign reserve_ready = gate && task_active && capture_reserve_ready;
 assign write_ready = gate && !busy && capture_write_ready;
 assign capture_out_ready = gate && final_in_ready;
 assign out_valid = gate && final_out_valid;
 assign tile_done = gate && final_done;
 always_ff @(posedge clk) begin
   if(reset) task_active <= 0;
   else begin
     if(begin_fire) task_active <= 1;
     if(out_valid && out_ready && out_index == 15) task_active <= 0;
   end
 end
 controller_score_capture capture(
   .begin_valid(begin_fire),.begin_ready(capture_begin_ready),
   .cmd_valid(cmd_valid && gate && task_active),.cmd_ready(capture_cmd_ready),
   .write_valid(write_valid && gate && !busy),.write_ready(capture_write_ready),
   .reserve_valid(reserve_valid && gate && task_active),.reserve_ready(capture_reserve_ready),
   .busy(capture_busy),.protocol_error(capture_error),
   .out_valid(capture_out_valid),.out_ready(capture_out_ready),
   .out_bits(capture_out_bits),.out_index(capture_out_index),.*);
 score_finalize finalize(
   .perf_class(perf_class),.perf_arith_active(perf_arith_active),
   .begin_valid(begin_fire),.begin_ready(final_begin_ready),
   .in_valid(capture_out_valid && gate),.in_ready(final_in_ready),
   .in_bits(capture_out_bits),.in_index(capture_out_index),
   .out_valid(final_out_valid),.out_ready(out_ready && gate),
   .tile_done(final_done),.protocol_error(final_error),.*);
endmodule
