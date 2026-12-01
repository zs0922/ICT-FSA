// Real controller score + online softmax + PV numerator + final normalization.
// V is feature-major, 16 key values per beat, externally supplied prototype port.
// Reset plus 96 invalid flush cycles remains mandatory for the unreset PE mesh.
module controller_attention (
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
 input logic value_valid, output logic value_ready,
 input logic [511:0] value_bits, input logic [7:0] value_index,
 output logic weight_valid, weight_ready,
 output logic [511:0] weight_bits, output logic [3:0] weight_index,
 output logic [15:0] weight_keep,
 output logic numerator_valid,numerator_ready,
 output logic [511:0] numerator_bits, output logic [7:0] numerator_index,
 output logic [11:0] perf_stage, output logic [3:0] perf_arith_active,
 output logic perf_mac_issue, output logic [4:0] perf_mac_lanes
);
 logic task_active,pv_started,norm_started,fresh_reg,last_reg;
 logic context_error,history_present,context_finished;
 logic [7:0] dim_reg,history_dim;
 logic inner_busy,inner_error,inner_begin_ready;
 logic inner_cmd_ready,inner_write_ready,inner_reserve_ready;
 logic inner_weight_valid,inner_weight_ready,inner_tile_done;
 logic pv_begin_ready,pv_weight_ready,pv_value_ready,pv_out_valid,pv_out_ready,pv_error;
 logic norm_begin_ready,norm_in_ready,norm_out_valid,norm_error;
 logic [511:0] norm_out_bits;
 logic [6:0] norm_out_index;
 wire gate=!reset && !flush && !protocol_error;
 wire begin_fire=begin_valid && begin_ready;
 // A full query task starts at key 0 and ends exactly on its final KV tile.
 // Empty KV contexts use one fully masked tile at key 0.
 wire expected_last=({1'b0,key_base}+33'd16)>={1'b0,kv_length};
 wire context_bad=(value_dim!=16 && value_dim!=64 && value_dim!=128) ||
   last_tile!=expected_last || (fresh && key_base!=0) ||
   (kv_length!=0 && key_base>=kv_length) || (kv_length==0 && key_base!=0) ||
   (!fresh && (!history_present || context_finished || value_dim!=history_dim));
 wire accepted_begin=begin_fire && !context_bad;
 wire pv_begin=gate && task_active && !pv_started && inner_weight_valid;
 wire norm_begin=gate && task_active && last_reg && !norm_started && pv_out_valid;
 wire job_complete=gate && task_active &&
   ((!last_reg && numerator_valid && numerator_ready && numerator_index==dim_reg-1'b1) ||
    (last_reg && out_valid && out_ready && out_index==dim_reg-1'b1));
 assign protocol_error=context_error || inner_error || pv_error || norm_error;
 assign busy=task_active || inner_busy || protocol_error;
 assign begin_ready=gate && !busy && inner_begin_ready && pv_begin_ready && norm_begin_ready;
 assign cmd_ready=gate && task_active && inner_cmd_ready;
 assign reserve_ready=gate && task_active && inner_reserve_ready;
 assign write_ready=gate && !busy && inner_write_ready;
 assign weight_valid=gate && pv_started && inner_weight_valid;
 assign weight_ready=gate && pv_started && pv_weight_ready;
 assign inner_weight_ready=weight_ready;
 assign value_ready=gate && pv_started && pv_value_ready;
 assign numerator_valid=gate && pv_out_valid;
 assign numerator_ready=gate && (last_reg ? (norm_started && norm_in_ready) : 1'b1);
 assign pv_out_ready=numerator_ready;
 assign out_valid=gate && last_reg && norm_out_valid;
 assign out_bits=norm_out_bits;
 assign out_index={1'b0,norm_out_index};
 assign out_keep=max_valid;
 always_ff @(posedge clk) begin
   if(reset) begin
     task_active<=0;pv_started<=0;norm_started<=0;fresh_reg<=0;last_reg<=0;
     context_error<=0;history_present<=0;context_finished<=0;
     dim_reg<=0;history_dim<=0;tile_done<=0;
   end else begin
     tile_done<=0;
     if(begin_fire && context_bad) context_error<=1;
     if(accepted_begin) begin
       task_active<=1;pv_started<=0;norm_started<=0;
       fresh_reg<=fresh;last_reg<=last_tile;dim_reg<=value_dim;
     end
     if(pv_begin && pv_begin_ready) pv_started<=1;
     if(norm_begin && norm_begin_ready) norm_started<=1;
     if(job_complete) begin
       task_active<=0;pv_started<=0;norm_started<=0;tile_done<=1;
       history_present<=1;history_dim<=dim_reg;context_finished<=last_reg;
     end
     if(numerator_valid) assert(!numerator_index[7]);
   end
 end
 controller_online_softmax scores(
   .perf_stage(perf_stage[5:0]),.perf_arith_active(perf_arith_active[1:0]),
   .begin_valid(accepted_begin),.begin_ready(inner_begin_ready),
   .cmd_valid(cmd_valid && gate && task_active),.cmd_ready(inner_cmd_ready),
   .write_valid(write_valid && gate && !busy),.write_ready(inner_write_ready),
   .reserve_valid(reserve_valid && gate && task_active),.reserve_ready(inner_reserve_ready),
   .busy(inner_busy),.protocol_error(inner_error),.tile_done(inner_tile_done),
   .out_valid(inner_weight_valid),.out_ready(inner_weight_ready),
   .out_bits(weight_bits),.out_keep(weight_keep),.out_index(weight_index),.*);
 pv_accumulate pv(
   .perf_class(perf_stage[8:6]),.perf_arith_active(perf_arith_active[2]),
   .perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),
   .begin_valid(pv_begin),.begin_ready(pv_begin_ready),
   .fresh(fresh_reg),.value_dim(dim_reg),.row_valid(max_valid),
   .weight_valid(weight_valid),.weight_ready(pv_weight_ready),
   .value_valid(value_valid && gate && pv_started),.value_ready(pv_value_ready),
   .out_valid(pv_out_valid),.out_ready(pv_out_ready),
   .out_bits(numerator_bits),.out_index(numerator_index),
   .tile_done(),.protocol_error(pv_error),.*);
 normalize norm(
   .perf_class(perf_stage[11:9]),.perf_arith_active(perf_arith_active[3]),
   .begin_valid(norm_begin),.begin_ready(norm_begin_ready),
   .value_dim(dim_reg),.denominator(denominator_bits),.row_valid(max_valid),
   .in_valid(numerator_valid && norm_started && last_reg),.in_ready(norm_in_ready),
   .numerator(numerator_bits),.in_index(numerator_index[6:0]),
   .out_valid(norm_out_valid),.out_ready(out_ready && gate && last_reg),
   .out_bits(norm_out_bits),.out_index(norm_out_index),
   .done(),.protocol_error(norm_error),.busy(),.*);
endmodule
