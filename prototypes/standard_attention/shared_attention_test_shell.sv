// Simulation adapter only; never instantiate in board hardware.
module shared_attention_test_shell (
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
 output logic qk_ar_valid, input logic qk_ar_ready,
 output logic [63:0] qk_ar_address, output logic [7:0] qk_ar_len,
 output logic [2:0] qk_ar_size, output logic [1:0] qk_ar_burst,
 input logic qk_r_valid, output logic qk_r_ready,
 input logic [255:0] qk_r_data, input logic [1:0] qk_r_resp,
 input logic qk_r_last
);
 // Simulation-only adapter: expose two backing memory models to the existing
 // oracle while enforcing one physical AR and one physical R beat per cycle.
 logic s_ar_valid,s_ar_ready,s_r_valid,s_r_ready,s_r_last;
 logic [63:0] s_ar_address; logic [7:0] s_ar_len;
 logic [2:0] s_ar_size; logic [1:0] s_ar_burst,s_ar_id,s_r_id,s_r_resp;
 logic [255:0] s_r_data;
 logic locked,owner,selected;
 assign qk_ar_valid=s_ar_valid && s_ar_id==0;
 assign ar_valid=s_ar_valid && s_ar_id==1;
 assign qk_ar_address=s_ar_address; assign ar_address=s_ar_address;
 assign qk_ar_len=s_ar_len; assign ar_len=s_ar_len;
 assign qk_ar_size=s_ar_size; assign ar_size=s_ar_size;
 assign qk_ar_burst=s_ar_burst; assign ar_burst=s_ar_burst;
 assign s_ar_ready=s_ar_id==0 ? qk_ar_ready : ar_ready;
 assign selected=locked ? owner : !qk_r_valid;
 assign s_r_valid=selected ? r_valid : qk_r_valid;
 assign s_r_data=selected ? r_data : qk_r_data;
 assign s_r_resp=selected ? r_resp : qk_r_resp;
 assign s_r_last=selected ? r_last : qk_r_last;
 assign s_r_id={1'b0,selected};
 assign qk_r_ready=s_r_ready && !selected;
 assign r_ready=s_r_ready && selected;
 always_ff @(posedge clk) begin
   if(reset) begin locked<=0;owner<=0;end
   else if(s_r_valid) begin
     if(s_r_ready) locked<=0;
     else begin locked<=1;owner<=selected;end
   end
 end
 shared_autonomous_attention dut(
   .perf_stage(),.perf_arith_active(),.perf_mac_issue(),.perf_mac_lanes(),
   .ar_valid(s_ar_valid),.ar_ready(s_ar_ready),.ar_address(s_ar_address),
   .ar_len(s_ar_len),.ar_size(s_ar_size),.ar_burst(s_ar_burst),.ar_id(s_ar_id),
   .r_valid(s_r_valid),.r_ready(s_r_ready),.r_data(s_r_data),
   .r_resp(s_r_resp),.r_last(s_r_last),.r_id(s_r_id),.*);
endmodule
