// Isolated memory-fed attention plus complete-tile AXI output writeback.
// No production frontend/crossbar wiring or resource/timing claim.
module writeback_controller_attention (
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
 output logic [11:0] perf_stage, output logic [3:0] perf_arith_active,
 output logic perf_mac_issue, output logic [4:0] perf_mac_lanes
);
 logic active,last_reg,compute_complete,writer_complete,writer_started,address_error;
 logic [63:0] output_address_reg;
 logic [7:0] value_dim_reg;
 logic compute_busy,compute_error,compute_begin_ready,compute_done;
 logic compute_cmd_ready,compute_write_ready,compute_reserve_ready,compute_out_valid;
 logic writer_start_ready,writer_busy,writer_done,writer_error,writer_in_ready;
 wire gate=!reset && !flush && !protocol_error;
 wire start_fire=begin_valid && begin_ready;
 // Validate the inclusive end address without truncating addition overflow.
 wire [64:0] output_bytes={57'd0,value_dim} << 6;
 wire [64:0] output_last={1'b0,output_address}+output_bytes-65'd1;
 wire bad_output=last_tile && ((output_address[4:0]!=0) || output_last[64]);
 wire accepted_begin=start_fire && !bad_output;
 // Compute validates its own descriptor on begin. Never authorize the writer
 // until the next cycle, when any compute descriptor error is visible.
 wire writer_start=gate && active && last_reg && !writer_started && compute_busy;
 wire execute_gate=gate && active && (!last_reg || writer_started);
 assign protocol_error=address_error || compute_error || writer_error;
 assign busy=active || compute_busy || writer_busy || protocol_error;
 assign begin_ready=gate && !busy && compute_begin_ready && writer_start_ready;
 assign cmd_ready=execute_gate && compute_cmd_ready;
 assign reserve_ready=execute_gate && compute_reserve_ready;
 assign write_ready=gate && !busy && compute_write_ready;
 // out_* are observability, not another output sink. External out_ready is a
 // test-only throttle; both sides of the one compute->writer handshake agree.
 assign out_valid=gate && active && last_reg && compute_out_valid && writer_in_ready;
 assign aw_size=3'd5;
 assign aw_burst=2'd1;
 assign w_strb=32'hffffffff;
 always_ff @(posedge clk) begin
   if(reset) begin
     active<=0;last_reg<=0;compute_complete<=0;writer_complete<=0;
     writer_started<=0;address_error<=0;output_address_reg<=0;value_dim_reg<=0;tile_done<=0;
   end else begin
     tile_done<=0;
     if(start_fire && bad_output) address_error<=1;
     if(accepted_begin) begin
       active<=1;last_reg<=last_tile;compute_complete<=0;writer_complete<=0;
       writer_started<=0;output_address_reg<=output_address;value_dim_reg<=value_dim;
     end
     if(writer_start && writer_start_ready) writer_started<=1;
     if(active && compute_done) compute_complete<=1;
     if(active && writer_done) writer_complete<=1;
     if(gate && active && (compute_complete || compute_done) &&
        (!last_reg || writer_complete || writer_done)) begin
       active<=0;tile_done<=1;
     end
   end
 end
 memory_controller_attention compute(
   .perf_stage(perf_stage),.perf_arith_active(perf_arith_active),
   .perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),
   .begin_valid(accepted_begin),.begin_ready(compute_begin_ready),
   .cmd_valid(cmd_valid && execute_gate),.cmd_ready(compute_cmd_ready),
   .reserve_valid(reserve_valid && execute_gate),.reserve_ready(compute_reserve_ready),
   .write_valid(write_valid && gate && !busy),.write_ready(compute_write_ready),
   .busy(compute_busy),.protocol_error(compute_error),.tile_done(compute_done),
   .out_valid(compute_out_valid),
   .out_ready(out_ready && gate && active && last_reg && writer_in_ready),.*);
 // Never gate AXI AW/W/B on aggregate error: accepted transactions must drain.
 // Complete data is buffered before writing; late bus errors invalidate the
 // whole destination. Reset is legal only after bus quiescence/fabric reset.
 AttentionOutputWrite writer(
   .clock(clk),.reset(reset),
   .io_start_valid(writer_start),.io_start_ready(writer_start_ready),
   .io_start_bits_address(output_address_reg),.io_start_bits_valueDim(value_dim_reg),
   .io_in_valid(compute_out_valid && gate && active && last_reg && out_ready),
   .io_in_ready(writer_in_ready),.io_in_bits_data(out_bits),.io_in_bits_index(out_index[6:0]),
   .io_aw_valid(aw_valid),.io_aw_ready(aw_ready),.io_aw_bits_address(aw_address),.io_aw_bits_len(aw_len),
   .io_w_valid(w_valid),.io_w_ready(w_ready),.io_w_bits_data(w_data),.io_w_bits_last(w_last),
   .io_b_valid(b_valid),.io_b_ready(b_ready),.io_b_bits_resp(b_resp),
   .io_busy(writer_busy),.io_done(writer_done),.io_error(writer_error));
endmodule
