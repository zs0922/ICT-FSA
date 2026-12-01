// CONTROL-ONLY TEST DOUBLE. No arithmetic or memory datapath acceptance.
// request_enable[0] forces inner_done; done_job_id counts accepted descriptors.
module autonomous_attention (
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
 output logic qk_ar_valid, input logic qk_ar_ready,
 output logic [63:0] qk_ar_address, output logic [7:0] qk_ar_len,
 output logic [2:0] qk_ar_size, output logic [1:0] qk_ar_burst,
 input logic qk_r_valid, output logic qk_r_ready,
 input logic [255:0] qk_r_data, input logic [1:0] qk_r_resp,
 input logic qk_r_last
);
 assign perf_stage=0; assign perf_arith_active=0; assign perf_mac_issue=0; assign perf_mac_lanes=0;
logic [31:0] accepted;
always_ff @(posedge clk) if(reset) accepted<=0; else if(desc_valid && desc_ready) accepted<=accepted+1;
assign tile_done=request_enable[0] && !reset;
assign desc_ready=!reset;
assign done_job_id=accepted;
assign cmd_valid='0;
assign cmd_dot='0;
assign cmd_addr='0;
assign cmd_ready='0;
assign write_valid='0;
assign write_addr='0;
for(genvar i_write_data=0;i_write_data<16;i_write_data++) assign write_data[i_write_data]='0;
assign write_ready='0;
assign ctrl_busy='0;
assign busy='0;
assign read_valid='0;
assign read_addr='0;
for(genvar i_read_data=0;i_read_data<16;i_read_data++) assign read_data[i_read_data]='0;
assign pe_valid='0;
for(genvar i_pe_ctrl=0;i_pe_ctrl<16;i_pe_ctrl++) assign pe_ctrl[i_pe_ctrl]='0;
for(genvar i_pe_data=0;i_pe_data<16;i_pe_data++) assign pe_data[i_pe_data]='0;
assign begin_valid='0;
assign begin_ready='0;
assign reserve_valid='0;
assign reserve_ready='0;
assign aligned_valid='0;
assign raw_valid='0;
assign aligned_bits='0;
assign raw_bits='0;
assign accepted_add='0;
assign out_valid='0;
assign out_bits='0;
assign out_index='0;
assign out_keep='0;
assign max_bits='0;
assign max_valid='0;
assign protocol_error='0;
assign alpha_bits='0;
assign denominator_bits='0;
assign score_valid='0;
assign score_ready='0;
assign score_bits='0;
assign tile_max_bits='0;
assign score_keep='0;
assign tile_max_valid='0;
assign score_index='0;
assign value_valid='0;
assign value_ready='0;
assign value_bits='0;
assign aw_valid='0;
assign aw_address='0;
assign aw_size='0;
assign w_valid='0;
assign w_data='0;
assign b_ready='0;
assign ar_valid='0;
assign ar_address='0;
assign ar_size='0;
assign r_ready='0;
assign weight_valid='0;
assign weight_ready='0;
assign weight_bits='0;
assign weight_keep='0;
assign numerator_valid='0;
assign numerator_ready='0;
assign numerator_bits='0;
assign qk_ar_valid='0;
assign qk_ar_address='0;
assign qk_ar_size='0;
assign qk_r_ready='0;
assign value_index='0;
assign aw_len='0;
assign aw_burst='0;
assign w_strb='0;
assign w_last='0;
assign ar_len='0;
assign ar_burst='0;
assign weight_index='0;
assign numerator_index='0;
assign qk_ar_len='0;
assign qk_ar_burst='0;
endmodule
