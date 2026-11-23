// Isolated full-AXI32 subset to AXI-Lite32 control-page bridge. Not a production
// diplomacy adapter. One outstanding transaction per direction, independent
// AW/W buffering, full address decode before low-eight-bit Lite addressing.
// Reset must be coordinated with both interfaces or performed when quiescent.
module attention_control_bridge #(
 parameter logic [63:0] PAGE_BASE=64'h0000000000009000
)(
 input logic clk,reset,
 input logic s_aw_valid, output logic s_aw_ready,
 input logic [63:0] s_aw_address, input logic [3:0] s_aw_id,
 input logic [7:0] s_aw_len, input logic [2:0] s_aw_size,
 input logic [1:0] s_aw_burst, input logic s_aw_lock,
 input logic s_w_valid, output logic s_w_ready,
 input logic [31:0] s_w_data, input logic [3:0] s_w_strb, input logic s_w_last,
 output logic s_b_valid, input logic s_b_ready,
 output logic [1:0] s_b_resp, output logic [3:0] s_b_id,
 input logic s_ar_valid, output logic s_ar_ready,
 input logic [63:0] s_ar_address, input logic [3:0] s_ar_id,
 input logic [7:0] s_ar_len, input logic [2:0] s_ar_size,
 input logic [1:0] s_ar_burst, input logic s_ar_lock,
 output logic s_r_valid, input logic s_r_ready,
 output logic [31:0] s_r_data, output logic [1:0] s_r_resp,
 output logic [3:0] s_r_id, output logic s_r_last,
 output logic m_aw_valid, input logic m_aw_ready, output logic [7:0] m_aw_address,
 output logic m_w_valid, input logic m_w_ready,
 output logic [31:0] m_w_data, output logic [3:0] m_w_strb,
 input logic m_b_valid, output logic m_b_ready, input logic [1:0] m_b_resp,
 output logic m_ar_valid, input logic m_ar_ready, output logic [7:0] m_ar_address,
 input logic m_r_valid, output logic m_r_ready,
 input logic [31:0] m_r_data, input logic [1:0] m_r_resp
);
 localparam W_COLLECT=2'd0,W_FORWARD=2'd1,W_RESPOND=2'd2;
 localparam R_IDLE=3'd0,R_ADDRESS=3'd1,R_DATA=3'd2,R_RESPOND=3'd3,R_ERROR=3'd4;
 logic [1:0] write_state;
 logic [2:0] read_state;
 logic aw_held,w_held,aw_legal,w_last,aw_sent,w_sent,framing_fault;
 logic [7:0] aw_offset,ar_offset;
 logic [31:0] w_data;
 logic [3:0] w_strb;
 logic [8:0] write_left,read_left;
 wire valid_aw=PAGE_BASE[7:0]==0 && s_aw_address[63:8]==PAGE_BASE[63:8] &&
   s_aw_address[1:0]==0 && s_aw_len==0 && s_aw_size==3'd2 &&
   (s_aw_burst==2'b00 || s_aw_burst==2'b01) && !s_aw_lock;
 wire valid_ar=PAGE_BASE[7:0]==0 && s_ar_address[63:8]==PAGE_BASE[63:8] &&
   s_ar_address[1:0]==0 && s_ar_len==0 && s_ar_size==3'd2 &&
   (s_ar_burst==2'b00 || s_ar_burst==2'b01) && !s_ar_lock;
 assign s_aw_ready=!reset && write_state==W_COLLECT && !aw_held && !framing_fault;
 // A framing fault stops NEW writes but must not cut off the declared beats
 // of the current malformed transaction. Never wait for an arbitrary WLAST.
 assign s_w_ready=!reset && write_state==W_COLLECT && !w_held && (!framing_fault || aw_held);
 assign m_aw_valid=!reset && write_state==W_FORWARD && !aw_sent;
 assign m_w_valid=!reset && write_state==W_FORWARD && !w_sent;
 assign m_aw_address=aw_offset;
 assign m_w_data=w_data;
 assign m_w_strb=w_strb;
 assign m_b_ready=!reset && write_state==W_FORWARD && aw_sent && w_sent;
 assign s_ar_ready=!reset && read_state==R_IDLE;
 assign m_ar_valid=!reset && read_state==R_ADDRESS;
 assign m_ar_address=ar_offset;
 assign m_r_ready=!reset && read_state==R_DATA;
 always_ff @(posedge clk) begin
   if(reset) begin
     write_state<=W_COLLECT;read_state<=R_IDLE;
     aw_held<=0;w_held<=0;aw_legal<=0;w_last<=0;aw_sent<=0;w_sent<=0;framing_fault<=0;
     aw_offset<=0;ar_offset<=0;w_data<=0;w_strb<=0;write_left<=0;read_left<=0;
     s_b_valid<=0;s_b_resp<=0;s_b_id<=0;
     s_r_valid<=0;s_r_data<=0;s_r_resp<=0;s_r_id<=0;s_r_last<=0;
   end else begin
     if(s_aw_valid && s_aw_ready) begin
       aw_held<=1;aw_offset<=s_aw_address[7:0];aw_legal<=valid_aw;
       write_left<={1'b0,s_aw_len}+9'd1;s_b_id<=s_aw_id;
     end
     if(s_w_valid && s_w_ready) begin
       w_held<=1;w_data<=s_w_data;w_strb<=s_w_strb;w_last<=s_w_last;
     end
     if(write_state==W_COLLECT && aw_held && w_held) begin
       if(w_last!=(write_left==9'd1)) framing_fault<=1;
       if(write_left==9'd1) begin
         if(aw_legal && w_last && !framing_fault) begin
           write_state<=W_FORWARD;aw_sent<=0;w_sent<=0;
         end else begin
           write_state<=W_RESPOND;s_b_valid<=1;s_b_resp<=2'b10;
         end
       end else begin
         write_left<=write_left-9'd1;w_held<=0;
       end
     end
     if(m_aw_valid && m_aw_ready) aw_sent<=1;
     if(m_w_valid && m_w_ready) w_sent<=1;
     if(m_b_valid && m_b_ready) begin
       s_b_valid<=1;s_b_resp<=m_b_resp;write_state<=W_RESPOND;
     end
     if(s_b_valid && s_b_ready) begin
       s_b_valid<=0;aw_held<=0;w_held<=0;write_state<=W_COLLECT;
     end
     if(s_ar_valid && s_ar_ready) begin
       ar_offset<=s_ar_address[7:0];s_r_id<=s_ar_id;
       read_left<={1'b0,s_ar_len}+9'd1;
       if(valid_ar) read_state<=R_ADDRESS;
       else begin
         read_state<=R_ERROR;s_r_valid<=1;s_r_data<=0;s_r_resp<=2'b10;
         s_r_last<=s_ar_len==0;
       end
     end
     if(m_ar_valid && m_ar_ready) read_state<=R_DATA;
     if(m_r_valid && m_r_ready) begin
       s_r_valid<=1;s_r_data<=m_r_data;s_r_resp<=m_r_resp;s_r_last<=1;
       read_state<=R_RESPOND;
     end
     if(s_r_valid && s_r_ready) begin
       if(read_state==R_ERROR && read_left>9'd1) begin
         read_left<=read_left-9'd1;s_r_last<=read_left==9'd2;
       end else begin
         s_r_valid<=0;read_state<=R_IDLE;
       end
     end
   end
 end
endmodule
