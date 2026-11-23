module nm37_control_path(input  clock,
input  reset,
output  auto_in_aw_ready,
input  auto_in_aw_valid,
input [31:0] auto_in_aw_bits_addr,
input [2:0] auto_in_aw_bits_prot,
output  auto_in_w_ready,
input  auto_in_w_valid,
input [31:0] auto_in_w_bits_data,
input [3:0] auto_in_w_bits_strb,
input  auto_in_b_ready,
output  auto_in_b_valid,
output [1:0] auto_in_b_bits_resp,
output  auto_in_ar_ready,
input  auto_in_ar_valid,
input [31:0] auto_in_ar_bits_addr,
input [2:0] auto_in_ar_bits_prot,
input  auto_in_r_ready,
output  auto_in_r_valid,
output [31:0] auto_in_r_bits_data,
output [1:0] auto_in_r_bits_resp,
output  auto_in_r_bits_last);
wire  ctrl_aw_ready;
wire  ctrl_aw_valid;
wire  ctrl_aw_bits_id;
wire [31:0] ctrl_aw_bits_addr;
wire [7:0] ctrl_aw_bits_len;
wire [2:0] ctrl_aw_bits_size;
wire [1:0] ctrl_aw_bits_burst;
wire  ctrl_aw_bits_lock;
wire  ctrl_w_ready;
wire  ctrl_w_valid;
wire [31:0] ctrl_w_bits_data;
wire [3:0] ctrl_w_bits_strb;
wire  ctrl_w_bits_last;
wire  ctrl_b_ready;
wire  ctrl_b_valid;
wire  ctrl_b_bits_id;
wire [1:0] ctrl_b_bits_resp;
wire  ctrl_ar_ready;
wire  ctrl_ar_valid;
wire  ctrl_ar_bits_id;
wire [31:0] ctrl_ar_bits_addr;
wire [7:0] ctrl_ar_bits_len;
wire [2:0] ctrl_ar_bits_size;
wire [1:0] ctrl_ar_bits_burst;
wire  ctrl_ar_bits_lock;
wire  ctrl_r_ready;
wire  ctrl_r_valid;
wire  ctrl_r_bits_id;
wire [31:0] ctrl_r_bits_data;
wire [1:0] ctrl_r_bits_resp;
wire  ctrl_r_bits_last;
AXI4Buffer buffer_inst(.clock(clock),.reset(reset),.auto_in_aw_ready(auto_in_aw_ready),.auto_in_aw_valid(auto_in_aw_valid),.auto_in_aw_bits_addr(auto_in_aw_bits_addr),.auto_in_aw_bits_prot(auto_in_aw_bits_prot),.auto_in_w_ready(auto_in_w_ready),.auto_in_w_valid(auto_in_w_valid),.auto_in_w_bits_data(auto_in_w_bits_data),.auto_in_w_bits_strb(auto_in_w_bits_strb),.auto_in_b_ready(auto_in_b_ready),.auto_in_b_valid(auto_in_b_valid),.auto_in_b_bits_resp(auto_in_b_bits_resp),.auto_in_ar_ready(auto_in_ar_ready),.auto_in_ar_valid(auto_in_ar_valid),.auto_in_ar_bits_addr(auto_in_ar_bits_addr),.auto_in_ar_bits_prot(auto_in_ar_bits_prot),.auto_in_r_ready(auto_in_r_ready),.auto_in_r_valid(auto_in_r_valid),.auto_in_r_bits_data(auto_in_r_bits_data),.auto_in_r_bits_resp(auto_in_r_bits_resp),.auto_in_r_bits_last(auto_in_r_bits_last),.auto_out_aw_ready(ctrl_aw_ready),.auto_out_aw_valid(ctrl_aw_valid),.auto_out_aw_bits_id(ctrl_aw_bits_id),.auto_out_aw_bits_addr(ctrl_aw_bits_addr),.auto_out_aw_bits_len(ctrl_aw_bits_len),.auto_out_aw_bits_size(ctrl_aw_bits_size),.auto_out_aw_bits_burst(ctrl_aw_bits_burst),.auto_out_aw_bits_lock(ctrl_aw_bits_lock),.auto_out_w_ready(ctrl_w_ready),.auto_out_w_valid(ctrl_w_valid),.auto_out_w_bits_data(ctrl_w_bits_data),.auto_out_w_bits_strb(ctrl_w_bits_strb),.auto_out_w_bits_last(ctrl_w_bits_last),.auto_out_b_ready(ctrl_b_ready),.auto_out_b_valid(ctrl_b_valid),.auto_out_b_bits_id(ctrl_b_bits_id),.auto_out_b_bits_resp(ctrl_b_bits_resp),.auto_out_ar_ready(ctrl_ar_ready),.auto_out_ar_valid(ctrl_ar_valid),.auto_out_ar_bits_id(ctrl_ar_bits_id),.auto_out_ar_bits_addr(ctrl_ar_bits_addr),.auto_out_ar_bits_len(ctrl_ar_bits_len),.auto_out_ar_bits_size(ctrl_ar_bits_size),.auto_out_ar_bits_burst(ctrl_ar_bits_burst),.auto_out_ar_bits_lock(ctrl_ar_bits_lock),.auto_out_r_ready(ctrl_r_ready),.auto_out_r_valid(ctrl_r_valid),.auto_out_r_bits_id(ctrl_r_bits_id),.auto_out_r_bits_data(ctrl_r_bits_data),.auto_out_r_bits_resp(ctrl_r_bits_resp),.auto_out_r_bits_last(ctrl_r_bits_last));
AXI4StandardAttention attention_inst(.clock(clock),.reset(reset),.auto_mem_out_aw_ready('0),.auto_mem_out_aw_valid(),.auto_mem_out_aw_bits_id(),.auto_mem_out_aw_bits_addr(),.auto_mem_out_aw_bits_len(),.auto_mem_out_aw_bits_size(),.auto_mem_out_aw_bits_burst(),.auto_mem_out_w_ready('0),.auto_mem_out_w_valid(),.auto_mem_out_w_bits_data(),.auto_mem_out_w_bits_strb(),.auto_mem_out_w_bits_last(),.auto_mem_out_b_ready(),.auto_mem_out_b_valid('0),.auto_mem_out_b_bits_id('0),.auto_mem_out_b_bits_resp('0),.auto_mem_out_ar_ready('0),.auto_mem_out_ar_valid(),.auto_mem_out_ar_bits_id(),.auto_mem_out_ar_bits_addr(),.auto_mem_out_ar_bits_len(),.auto_mem_out_ar_bits_size(),.auto_mem_out_ar_bits_burst(),.auto_mem_out_r_ready(),.auto_mem_out_r_valid('0),.auto_mem_out_r_bits_id('0),.auto_mem_out_r_bits_data('0),.auto_mem_out_r_bits_resp('0),.auto_mem_out_r_bits_last('0),.auto_config_in_aw_ready(ctrl_aw_ready),.auto_config_in_aw_valid(ctrl_aw_valid),.auto_config_in_aw_bits_id(ctrl_aw_bits_id),.auto_config_in_aw_bits_addr(ctrl_aw_bits_addr),.auto_config_in_aw_bits_len(ctrl_aw_bits_len),.auto_config_in_aw_bits_size(ctrl_aw_bits_size),.auto_config_in_aw_bits_burst(ctrl_aw_bits_burst),.auto_config_in_aw_bits_lock(ctrl_aw_bits_lock),.auto_config_in_w_ready(ctrl_w_ready),.auto_config_in_w_valid(ctrl_w_valid),.auto_config_in_w_bits_data(ctrl_w_bits_data),.auto_config_in_w_bits_strb(ctrl_w_bits_strb),.auto_config_in_w_bits_last(ctrl_w_bits_last),.auto_config_in_b_ready(ctrl_b_ready),.auto_config_in_b_valid(ctrl_b_valid),.auto_config_in_b_bits_id(ctrl_b_bits_id),.auto_config_in_b_bits_resp(ctrl_b_bits_resp),.auto_config_in_ar_ready(ctrl_ar_ready),.auto_config_in_ar_valid(ctrl_ar_valid),.auto_config_in_ar_bits_id(ctrl_ar_bits_id),.auto_config_in_ar_bits_addr(ctrl_ar_bits_addr),.auto_config_in_ar_bits_len(ctrl_ar_bits_len),.auto_config_in_ar_bits_size(ctrl_ar_bits_size),.auto_config_in_ar_bits_burst(ctrl_ar_bits_burst),.auto_config_in_ar_bits_lock(ctrl_ar_bits_lock),.auto_config_in_r_ready(ctrl_r_ready),.auto_config_in_r_valid(ctrl_r_valid),.auto_config_in_r_bits_id(ctrl_r_bits_id),.auto_config_in_r_bits_data(ctrl_r_bits_data),.auto_config_in_r_bits_resp(ctrl_r_bits_resp),.auto_config_in_r_bits_last(ctrl_r_bits_last));
endmodule
