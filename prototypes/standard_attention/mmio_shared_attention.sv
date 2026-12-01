// Prototype control + full autonomous shared-memory datapath. No board base/CDC wrapper.
// External reset requires fabric quiescence and 96 subsequent flush cycles.
module mmio_shared_attention (
 input logic  clk,
 input logic  reset,
 input logic  flush,
 output logic  busy,
 output logic  tile_done,
 output logic  protocol_error,
 output logic  aw_valid,
 input logic  aw_ready,
 output logic [63:0] aw_address,
 output logic [7:0] aw_len,
 output logic [2:0] aw_size,
 output logic [1:0] aw_burst,
 output logic  w_valid,
 input logic  w_ready,
 output logic [255:0] w_data,
 output logic [31:0] w_strb,
 output logic  w_last,
 input logic  b_valid,
 output logic  b_ready,
 input logic [1:0] b_resp,
 output logic  ar_valid,
 input logic  ar_ready,
 output logic [63:0] ar_address,
 output logic [7:0] ar_len,
 output logic [2:0] ar_size,
 output logic [1:0] ar_burst,
 input logic  r_valid,
 output logic  r_ready,
 input logic [255:0] r_data,
 input logic [1:0] r_resp,
 input logic  r_last,
 output logic [31:0] done_job_id,
 output logic [1:0] ar_id,
 input logic [1:0] r_id,
 input logic  s_aw_valid,
 output logic  s_aw_ready,
 input logic [7:0] s_aw_address,
 input logic  s_w_valid,
 output logic  s_w_ready,
 input logic [31:0] s_w_data,
 input logic [3:0] s_w_strb,
 output logic  s_b_valid,
 input logic  s_b_ready,
 output logic [1:0] s_b_resp,
 input logic  s_ar_valid,
 output logic  s_ar_ready,
 input logic [7:0] s_ar_address,
 output logic  s_r_valid,
 input logic  s_r_ready,
 output logic [31:0] s_r_data,
 output logic [1:0] s_r_resp

);
 // Passive MET1 observation. These signals never drive the compute datapath.
 logic metrics_start,metrics_stop,metrics_running,metrics_valid;
 logic metrics_overflow,metrics_fault,metrics_partial;
 logic [6:0] metrics_index;
 logic [63:0] metrics_value;
 logic [31:0] metrics_epoch;
 logic [11:0] perf_stage;
 logic [3:0] perf_arith_active;
 logic perf_mac_issue;
 logic [4:0] perf_mac_lanes;
 logic [15:0] m_score_keep;
 logic m_cmd_valid,m_cmd_ready,m_cmd_dot,m_score_valid,m_score_ready,m_weight_valid,m_weight_ready,m_value_valid,m_value_ready,m_numerator_valid,m_numerator_ready,m_out_valid;

 logic  fresh ;
 logic [7:0] head_dim ;
 logic  causal ;
 logic [31:0] query_base ;
 logic [31:0] key_base ;
 logic [31:0] query_end ;
 logic [31:0] kv_length ;
 logic [7:0] value_dim ;
 logic  last_tile ;
 logic [63:0] value_address ;
 logic [63:0] output_address ;
 logic  desc_valid ;
 logic  desc_ready ;
 logic [63:0] qk_address ;
 logic [63:0] memory_base ;
 logic [63:0] memory_limit ;
 logic [63:0] q_identity ;
 logic [31:0] job_id ;
 logic [31:0] context_id ;
 attention_mmio control(.metrics_start(metrics_start),.metrics_stop(metrics_stop),.metrics_index(metrics_index),.metrics_value(metrics_value),.metrics_running(metrics_running),.metrics_valid(metrics_valid),.metrics_overflow(metrics_overflow),.metrics_fault(metrics_fault),.metrics_partial(metrics_partial),.metrics_epoch(metrics_epoch),.clk(clk),.reset(reset),.s_aw_valid(s_aw_valid),.s_aw_ready(s_aw_ready),.s_aw_address(s_aw_address),.s_w_valid(s_w_valid),.s_w_ready(s_w_ready),.s_w_data(s_w_data),.s_w_strb(s_w_strb),.s_b_valid(s_b_valid),.s_b_ready(s_b_ready),.s_b_resp(s_b_resp),.s_ar_valid(s_ar_valid),.s_ar_ready(s_ar_ready),.s_ar_address(s_ar_address),.s_r_valid(s_r_valid),.s_r_ready(s_r_ready),.s_r_data(s_r_data),.s_r_resp(s_r_resp),.desc_valid(desc_valid),.desc_ready(desc_ready),.core_busy(busy),.core_error(protocol_error),.core_done(tile_done),.core_done_job_id(done_job_id),.head_dim(head_dim),.value_dim(value_dim),.fresh(fresh),.last_tile(last_tile),.causal(causal),.query_base(query_base),.query_end(query_end),.key_base(key_base),.kv_length(kv_length),.qk_address(qk_address),.value_address(value_address),.output_address(output_address),.memory_base(memory_base),.memory_limit(memory_limit),.q_identity(q_identity),.job_id(job_id),.context_id(context_id));
 shared_autonomous_attention datapath(.perf_stage(perf_stage),.perf_arith_active(perf_arith_active),.perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),.clk(clk),.reset(reset),.flush(flush),.cmd_valid(m_cmd_valid),.cmd_dot(m_cmd_dot),.cmd_addr(),.cmd_ready(m_cmd_ready),.write_valid(),.write_addr(),.write_data(),.write_ready(),.ctrl_busy(),.busy(busy),.read_valid(),.read_addr(),.read_data(),.pe_valid(),.pe_ctrl(),.pe_data(),.fresh(fresh),.begin_valid(),.begin_ready(),.head_dim(head_dim),.causal(causal),.query_base(query_base),.key_base(key_base),.query_end(query_end),.kv_length(kv_length),.reserve_valid(),.reserve_ready(),.aligned_valid(),.raw_valid(),.aligned_bits(),.raw_bits(),.request_enable(16'hffff),.response_enable(16'hffff),.accepted_add(),.out_valid(m_out_valid),.out_ready(1'b1),.out_bits(),.out_index(),.out_keep(),.max_bits(),.max_valid(),.tile_done(tile_done),.protocol_error(protocol_error),.alpha_bits(),.denominator_bits(),.score_valid(m_score_valid),.score_ready(m_score_ready),.score_bits(),.tile_max_bits(),.score_keep(m_score_keep),.tile_max_valid(),.score_index(),.value_dim(value_dim),.last_tile(last_tile),.value_valid(m_value_valid),.value_ready(m_value_ready),.value_bits(),.value_index(),.value_address(value_address),.output_address(output_address),.aw_valid(aw_valid),.aw_ready(aw_ready),.aw_address(aw_address),.aw_len(aw_len),.aw_size(aw_size),.aw_burst(aw_burst),.w_valid(w_valid),.w_ready(w_ready),.w_data(w_data),.w_strb(w_strb),.w_last(w_last),.b_valid(b_valid),.b_ready(b_ready),.b_resp(b_resp),.ar_valid(ar_valid),.ar_ready(ar_ready),.ar_address(ar_address),.ar_len(ar_len),.ar_size(ar_size),.ar_burst(ar_burst),.r_valid(r_valid),.r_ready(r_ready),.r_data(r_data),.r_resp(r_resp),.r_last(r_last),.weight_valid(m_weight_valid),.weight_ready(m_weight_ready),.weight_bits(),.weight_index(),.weight_keep(),.numerator_valid(m_numerator_valid),.numerator_ready(m_numerator_ready),.numerator_bits(),.numerator_index(),.desc_valid(desc_valid),.desc_ready(desc_ready),.qk_address(qk_address),.memory_base(memory_base),.memory_limit(memory_limit),.q_identity(q_identity),.job_id(job_id),.context_id(context_id),.done_job_id(done_job_id),.ar_id(ar_id),.r_id(r_id));
 attention_metrics metrics(
   .clk(clk),.reset(reset),.start(metrics_start),.stop(metrics_stop),
   .core_busy(busy),.core_error(protocol_error),
   .desc_fire(desc_valid && desc_ready),.done_fire(tile_done),
   .cmd_valid(m_cmd_valid),
   .cmd_ready(m_cmd_ready),
   .cmd_dot(m_cmd_dot),
   .score_valid(m_score_valid),
   .score_ready(m_score_ready),
   .weight_valid(m_weight_valid),
   .weight_ready(m_weight_ready),
   .value_valid(m_value_valid),
   .value_ready(m_value_ready),
   .numerator_valid(m_numerator_valid),
   .numerator_ready(m_numerator_ready),
   .out_valid(m_out_valid),
   .score_keep(m_score_keep),.out_ready(1'b1),
   .ar_valid(ar_valid),.ar_ready(ar_ready),.ar_len(ar_len),
   .r_valid(r_valid),.r_ready(r_ready),
   .aw_valid(aw_valid),.aw_ready(aw_ready),.w_valid(w_valid),.w_ready(w_ready),.w_last(w_last),
   .b_valid(b_valid),.b_ready(b_ready),
   .perf_stage(perf_stage),.perf_arith_active(perf_arith_active),
   .perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),
   .read_index(metrics_index),.read_value(metrics_value),
   .running(metrics_running),.snapshot_valid(metrics_valid),.overflow(metrics_overflow),
   .fault_seen(metrics_fault),.partial(metrics_partial),.epoch(metrics_epoch));
endmodule
