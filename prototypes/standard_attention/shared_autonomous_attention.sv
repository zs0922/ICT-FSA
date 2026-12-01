// Prototype: single shared read master, separate unchanged write master.
// Local read IDs require diplomacy remapping before board use.
// Fault closes publication/admission; child buses continue draining.
module shared_autonomous_attention (
 output logic [11:0] perf_stage,
 output logic [3:0] perf_arith_active,
 output logic perf_mac_issue,
 output logic [4:0] perf_mac_lanes,
 input logic clk, reset, flush,
 output logic cmd_valid, cmd_dot,
 output logic [8:0] cmd_addr,
 output logic cmd_ready,
 output logic write_valid,
 output logic [8:0] write_addr,
 output logic [15:0] write_data [0:15],
 output logic write_ready,
 output logic ctrl_busy, busy,
 output logic read_valid,
 output logic [8:0] read_addr,
 output logic [15:0] read_data [0:15],
 output logic [15:0] pe_valid,
 output logic [8:0] pe_ctrl [0:15],
 output logic [15:0] pe_data [0:15],
 input logic fresh,
 output logic begin_valid,
 output logic begin_ready,
 input logic [7:0] head_dim,
 input logic causal,
 input logic [31:0] query_base, key_base, query_end, kv_length,
 output logic reserve_valid,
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
 input logic [63:0] value_address, output_address,
 output logic aw_valid, input logic aw_ready,
 output logic [63:0] aw_address, output logic [7:0] aw_len,
 output logic [2:0] aw_size, output logic [1:0] aw_burst,
 output logic w_valid, input logic w_ready,
 output logic [255:0] w_data, output logic [31:0] w_strb, output logic w_last,
 input logic b_valid, output logic b_ready, input logic [1:0] b_resp,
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
 input logic desc_valid, output logic desc_ready,
 input logic [63:0] qk_address, memory_base, memory_limit, q_identity,
 input logic [31:0] job_id, context_id,
 output logic [31:0] done_job_id,
 output logic [1:0] ar_id, input logic [1:0] r_id

);
 logic inner_error, inner_busy, inner_done, inner_desc_ready, router_error, router_busy, router_fault_now;
 logic inner_desc_valid;
 logic [1:0] u_ar_valid,u_ar_ready,u_r_valid,u_r_ready,u_r_last;
 logic [63:0] u_ar_address[0:1]; logic [7:0] u_ar_len[0:1];
 logic [2:0] u_ar_size[0:1]; logic [1:0] u_ar_burst[0:1],u_r_resp[0:1];
 logic [255:0] u_r_data[0:1];
 assign protocol_error=inner_error || router_error || router_fault_now;
 assign busy=inner_busy || router_busy || protocol_error;
 assign desc_ready=inner_desc_ready && !router_error && !router_fault_now && !router_busy;
 assign inner_desc_valid=desc_valid && !router_error && !router_fault_now && !router_busy;
 assign tile_done=inner_done && !router_error && !router_fault_now;
 attention_shared_read router(
   .clk(clk),.reset(reset),.u_ar_valid(u_ar_valid),.u_ar_ready(u_ar_ready),
   .u_ar_address(u_ar_address),.u_ar_len(u_ar_len),.u_ar_size(u_ar_size),.u_ar_burst(u_ar_burst),
   .u_r_valid(u_r_valid),.u_r_ready(u_r_ready),.u_r_data(u_r_data),.u_r_resp(u_r_resp),.u_r_last(u_r_last),
   .m_ar_valid(ar_valid),.m_ar_ready(ar_ready),.m_ar_address(ar_address),.m_ar_len(ar_len),
   .m_ar_size(ar_size),.m_ar_burst(ar_burst),.m_ar_id(ar_id),
   .m_r_valid(r_valid),.m_r_ready(r_ready),.m_r_data(r_data),.m_r_resp(r_resp),.m_r_last(r_last),.m_r_id(r_id),
   .protocol_error(router_error),.busy(router_busy),.fault_now(router_fault_now));
 autonomous_attention core(
   .desc_valid(inner_desc_valid),.desc_ready(inner_desc_ready),
   .protocol_error(inner_error),.busy(inner_busy),.tile_done(inner_done),
   .qk_ar_valid(u_ar_valid[0]),.qk_ar_ready(u_ar_ready[0]),.qk_ar_address(u_ar_address[0]),
   .qk_ar_len(u_ar_len[0]),.qk_ar_size(u_ar_size[0]),.qk_ar_burst(u_ar_burst[0]),
   .qk_r_valid(u_r_valid[0]),.qk_r_ready(u_r_ready[0]),.qk_r_data(u_r_data[0]),
   .qk_r_resp(u_r_resp[0]),.qk_r_last(u_r_last[0]),
   .ar_valid(u_ar_valid[1]),.ar_ready(u_ar_ready[1]),.ar_address(u_ar_address[1]),
   .ar_len(u_ar_len[1]),.ar_size(u_ar_size[1]),.ar_burst(u_ar_burst[1]),
   .r_valid(u_r_valid[1]),.r_ready(u_r_ready[1]),.r_data(u_r_data[1]),
   .r_resp(u_r_resp[1]),.r_last(u_r_last[1]),.*);
endmodule
