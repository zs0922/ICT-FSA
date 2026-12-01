// Isolated autonomous single-KV-tile job scheduler. Not production frontend.
// Reset requires all external AXI transactions quiescent/coordinated reset,
// followed by 96 flush clocks. flush is not runtime pause/cancellation.
// Caller aperture is trusted metadata, not authenticated memory ownership.
module autonomous_attention (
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
 input logic qk_r_last,
 output logic [11:0] perf_stage, output logic [3:0] perf_arith_active,
 output logic perf_mac_issue, output logic [4:0] perf_mac_lanes
);
 logic [0:0] saved_fresh;
 logic [7:0] saved_head_dim;
 logic [0:0] saved_causal;
 logic [31:0] saved_query_base;
 logic [31:0] saved_query_end;
 logic [31:0] saved_key_base;
 logic [31:0] saved_kv_length;
 logic [7:0] saved_value_dim;
 logic [0:0] saved_last_tile;
 logic [63:0] saved_value_address;
 logic [63:0] saved_output_address;
 logic [63:0] saved_qk_address;
 logic [63:0] saved_q_identity;
 logic [31:0] saved_job_id;
 logic [31:0] saved_context_id;
 localparam IDLE=0, FETCH_START=1, FETCH_WAIT=2, BEGIN=3, LOAD=4,
            RESERVE=5, DOT=6, WAIT=7;
 logic [3:0] state, slice_index;
 logic local_error, inner_error, inner_busy, inner_done;
 logic qk_start_ready,qk_busy,qk_done,qk_error,qk_out_valid,qk_out_ready;
 logic [255:0] qk_out_data;
 logic [8:0] qk_out_address;
 logic history_present,history_closed;
 logic [7:0] history_head_dim,history_value_dim;
 logic history_causal;
 logic [31:0] history_query_base,history_query_end,history_kv_length,history_key_base,history_context_id;
 logic [63:0] history_q_identity;
 wire gate=!reset && !flush && !protocol_error;
 wire [64:0] qk_end={1'b0,qk_address}+({57'd0,head_dim}<<6);
 wire [64:0] value_end={1'b0,value_address}+({57'd0,value_dim}<<6);
 wire [64:0] output_end={1'b0,output_address}+({57'd0,value_dim}<<6);
 wire bad_qk=qk_address[4:0]!=0 || qk_end[64] ||
   qk_address<memory_base || qk_end>{1'b0,memory_limit};
 wire bad_value=value_address[4:0]!=0 || value_end[64] ||
   value_address<memory_base || value_end>{1'b0,memory_limit};
 wire bad_output=last_tile && (output_address[4:0]!=0 || output_end[64] ||
   output_address<memory_base || output_end>{1'b0,memory_limit} ||
   ({1'b0,output_address}<qk_end && {1'b0,qk_address}<output_end) ||
   ({1'b0,output_address}<value_end && {1'b0,value_address}<output_end));
 wire expected_last=({1'b0,key_base}+33'd16)>={1'b0,kv_length};
 wire bad_context=!fresh && (!history_present || history_closed ||
   head_dim!=history_head_dim || value_dim!=history_value_dim || causal!=history_causal ||
   query_base!=history_query_base || query_end!=history_query_end || kv_length!=history_kv_length ||
   context_id!=history_context_id || q_identity!=history_q_identity ||
   {1'b0,key_base}!=({1'b0,history_key_base}+33'd16));
 wire descriptor_bad=(head_dim!=16 && head_dim!=64 && head_dim!=128) ||
   (value_dim!=16 && value_dim!=64 && value_dim!=128) ||
   query_base>query_end || query_base>32'hfffffff0 || key_base>32'hfffffff0 ||
   (fresh && key_base!=0) || last_tile!=expected_last ||
   (kv_length!=0 && key_base>=kv_length) || (kv_length==0 && key_base!=0) ||
   memory_base>=memory_limit || bad_qk || bad_value || bad_output || bad_context;
 assign protocol_error=local_error || inner_error || qk_error;
 assign busy=(state!=IDLE) || inner_busy || qk_busy || protocol_error;
 assign desc_ready=gate && !busy;
 assign begin_valid=gate && state==BEGIN;
 assign cmd_valid=gate && (state==LOAD || state==DOT);
 assign cmd_dot=state==DOT;
 assign cmd_addr={slice_index,5'b00000}+(cmd_dot ? 9'd16 : 9'd0);
 assign reserve_valid=gate && state==RESERVE;
 assign write_valid=gate && state==FETCH_WAIT && qk_out_valid;
 assign write_addr=qk_out_address;
 assign qk_out_ready=gate && state==FETCH_WAIT && write_ready;
 for(genvar i=0;i<16;i=i+1) assign write_data[i]=qk_out_data[i*16+:16];
 assign qk_ar_size=3'd5;
 assign qk_ar_burst=2'd1;
 always_ff @(posedge clk) begin
   if(reset) begin
     state<=IDLE;slice_index<=0;local_error<=0;tile_done<=0;done_job_id<=0;
     history_present<=0;history_closed<=0;history_head_dim<=0;history_value_dim<=0;
     history_causal<=0;history_query_base<=0;history_query_end<=0;history_kv_length<=0;
     history_key_base<=0;history_context_id<=0;history_q_identity<=0;
     saved_fresh<=0;
     saved_head_dim<=0;
     saved_causal<=0;
     saved_query_base<=0;
     saved_query_end<=0;
     saved_key_base<=0;
     saved_kv_length<=0;
     saved_value_dim<=0;
     saved_last_tile<=0;
     saved_value_address<=0;
     saved_output_address<=0;
     saved_qk_address<=0;
     saved_q_identity<=0;
     saved_job_id<=0;
     saved_context_id<=0;
   end else begin
     tile_done<=0;
     if(desc_valid && desc_ready) begin
       if(descriptor_bad) local_error<=1;
       else begin
         state<=FETCH_START;slice_index<=0;
         saved_fresh<=fresh;
         saved_head_dim<=head_dim;
         saved_causal<=causal;
         saved_query_base<=query_base;
         saved_query_end<=query_end;
         saved_key_base<=key_base;
         saved_kv_length<=kv_length;
         saved_value_dim<=value_dim;
         saved_last_tile<=last_tile;
         saved_value_address<=value_address;
         saved_output_address<=output_address;
         saved_qk_address<=qk_address;
         saved_q_identity<=q_identity;
         saved_job_id<=job_id;
         saved_context_id<=context_id;
       end
     end
     if(gate) case(state)
       FETCH_START: if(qk_start_ready) state<=FETCH_WAIT;
       FETCH_WAIT: if(qk_done) state<=BEGIN;
       BEGIN: if(begin_ready) state<=LOAD;
       LOAD: if(cmd_ready) state<=RESERVE;
       RESERVE: if(reserve_ready) state<=DOT;
       DOT: if(cmd_ready) begin
         if(slice_index+4'd1==saved_head_dim[7:4]) state<=WAIT;
         else begin slice_index<=slice_index+4'd1;state<=LOAD;end
       end
       WAIT: if(inner_done) begin
         state<=IDLE;tile_done<=1;done_job_id<=saved_job_id;
         history_present<=1;history_closed<=saved_last_tile;
         history_head_dim<=saved_head_dim;history_value_dim<=saved_value_dim;
         history_causal<=saved_causal;history_query_base<=saved_query_base;
         history_query_end<=saved_query_end;history_kv_length<=saved_kv_length;
         history_key_base<=saved_key_base;history_context_id<=saved_context_id;
         history_q_identity<=saved_q_identity;
       end
       default: begin end
     endcase
   end
 end
 // AXI valids and response-ready are never masked by aggregate error.
 AttentionQKFetch qk_reader(
   .clock(clk),.reset(reset),.io_start_valid(gate && state==FETCH_START),
   .io_start_ready(qk_start_ready),.io_start_bits_address(saved_qk_address),
   .io_start_bits_headDim(saved_head_dim),
   .io_ar_valid(qk_ar_valid),.io_ar_ready(qk_ar_ready),
   .io_ar_bits_address(qk_ar_address),.io_ar_bits_len(qk_ar_len),
   .io_r_valid(qk_r_valid),.io_r_ready(qk_r_ready),.io_r_bits_data(qk_r_data),
   .io_r_bits_resp(qk_r_resp),.io_r_bits_last(qk_r_last),
   .io_out_valid(qk_out_valid),.io_out_ready(qk_out_ready),
   .io_out_bits_address(qk_out_address),.io_out_bits_data(qk_out_data),
   .io_busy(qk_busy),.io_done(qk_done),.io_error(qk_error));
 writeback_controller_attention compute(
   .perf_stage(perf_stage),.perf_arith_active(perf_arith_active),
   .perf_mac_issue(perf_mac_issue),.perf_mac_lanes(perf_mac_lanes),
   .busy(inner_busy),.protocol_error(inner_error),.tile_done(inner_done),
   .fresh(saved_fresh),
   .head_dim(saved_head_dim),
   .causal(saved_causal),
   .query_base(saved_query_base),
   .query_end(saved_query_end),
   .key_base(saved_key_base),
   .kv_length(saved_kv_length),
   .value_dim(saved_value_dim),
   .last_tile(saved_last_tile),
   .value_address(saved_value_address),
   .output_address(saved_output_address),
   .*);
endmodule
