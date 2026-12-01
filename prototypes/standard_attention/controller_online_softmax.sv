// Real controller/SRAM/mesh score chain -> cross-tile online softmax statistics.
// Weights remain unnormalized; PV and final division are separate future work.
// Reset plus 96 invalid flush cycles is mandatory, just as for the score chain.
module controller_online_softmax (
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
 output logic [3:0] out_index,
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
 output logic [5:0] perf_stage, output logic [1:0] perf_arith_active
);
 logic task_active, online_started, fresh_reg, context_error;
 logic inner_busy, inner_error, online_busy, online_error;
 logic inner_begin_ready, online_begin_ready;
 logic inner_cmd_ready, inner_write_ready, inner_reserve_ready;
 logic inner_out_valid, online_in_ready, online_out_valid, online_done;
 logic have_history;
 logic [7:0] pending_dim, history_dim;
 logic pending_causal, history_causal;
 logic [31:0] pending_qb, pending_qe, pending_kl, pending_kb;
 logic [31:0] history_qb, history_qe, history_kl, history_kb;
 wire gate = !reset && !flush && !protocol_error;
 wire begin_fire = begin_valid && begin_ready;
 // A continuation may only advance exactly one key tile in the same query
 // context. Full-width addition explicitly rejects wraparound at 2^32.
 wire context_bad = !fresh && (!have_history || head_dim != history_dim ||
   causal != history_causal || query_base != history_qb || query_end != history_qe ||
   kv_length != history_kl || {1'b0,key_base} != ({1'b0,history_kb} + 33'd16));
 wire accepted_begin = begin_fire && !context_bad;
 wire online_begin = gate && task_active && !online_started && inner_out_valid;
 assign protocol_error = context_error || inner_error || online_error;
 assign busy = task_active || inner_busy || online_busy || protocol_error;
 assign begin_ready = gate && !busy && inner_begin_ready && online_begin_ready;
 assign cmd_ready = gate && task_active && inner_cmd_ready;
 assign reserve_ready = gate && task_active && inner_reserve_ready;
 assign write_ready = gate && !busy && inner_write_ready;
 assign score_valid = gate && online_started && inner_out_valid;
 assign score_ready = gate && online_started && online_in_ready;
 assign out_valid = gate && online_out_valid;
 assign tile_done = gate && online_done;
 always_ff @(posedge clk) begin
   if(reset) begin
     task_active<=0;online_started<=0;fresh_reg<=0;context_error<=0;have_history<=0;
     pending_dim<=0;pending_causal<=0;pending_qb<=0;pending_qe<=0;pending_kl<=0;pending_kb<=0;
     history_dim<=0;history_causal<=0;history_qb<=0;history_qe<=0;history_kl<=0;history_kb<=0;
   end else begin
     if(begin_fire && context_bad) context_error<=1;
     if(accepted_begin) begin
       task_active<=1;online_started<=0;fresh_reg<=fresh;
       pending_dim<=head_dim;pending_causal<=causal;
       pending_qb<=query_base;pending_qe<=query_end;pending_kl<=kv_length;pending_kb<=key_base;
     end
     if(online_begin && online_begin_ready) online_started<=1;
     if(out_valid && out_ready && out_index==15) begin
       task_active<=0;online_started<=0;have_history<=1;
       history_dim<=pending_dim;history_causal<=pending_causal;
       history_qb<=pending_qb;history_qe<=pending_qe;history_kl<=pending_kl;history_kb<=pending_kb;
     end
   end
 end
 controller_score_finalize scores(
   .perf_class(perf_stage[2:0]),.perf_arith_active(perf_arith_active[0]),
   .begin_valid(accepted_begin),.begin_ready(inner_begin_ready),
   .cmd_valid(cmd_valid && gate && task_active),.cmd_ready(inner_cmd_ready),
   .write_valid(write_valid && gate && !busy),.write_ready(inner_write_ready),
   .reserve_valid(reserve_valid && gate && task_active),.reserve_ready(inner_reserve_ready),
   .busy(inner_busy),.protocol_error(inner_error),
   .out_valid(inner_out_valid),.out_ready(score_ready),
   .out_bits(score_bits),.out_keep(score_keep),.out_index(score_index),
   .max_bits(tile_max_bits),.max_valid(tile_max_valid),.tile_done(),.*);
 online_softmax online(
   .perf_class(perf_stage[5:3]),.perf_arith_active(perf_arith_active[1]),
   .begin_valid(online_begin),.begin_ready(online_begin_ready),.fresh(fresh_reg),
   .in_valid(score_valid),.in_ready(online_in_ready),
   .in_bits(score_bits),.in_keep(score_keep),.in_index(score_index),
   .out_valid(online_out_valid),.out_ready(out_ready && gate),
   .busy(online_busy),.protocol_error(online_error),.tile_done(online_done),.*);
endmodule
