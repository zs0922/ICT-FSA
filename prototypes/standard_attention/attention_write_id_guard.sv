// Single-outstanding write-response ownership guard. Local AWID is fixed zero;
// a board interconnect must remap/restore this ID. No burst-length/strobe check.
module attention_write_id_guard (
 input logic clk, reset,
 input logic u_aw_valid, output logic u_aw_ready,
 input logic [63:0] u_aw_address, input logic [7:0] u_aw_len,
 input logic [2:0] u_aw_size, input logic [1:0] u_aw_burst,
 input logic u_w_valid, output logic u_w_ready,
 input logic [255:0] u_w_data, input logic [31:0] u_w_strb, input logic u_w_last,
 output logic u_b_valid, input logic u_b_ready, output logic [1:0] u_b_resp,
 output logic m_aw_valid, input logic m_aw_ready,
 output logic [63:0] m_aw_address, output logic [7:0] m_aw_len,
 output logic [2:0] m_aw_size, output logic [1:0] m_aw_burst, output logic [1:0] m_aw_id,
 output logic m_w_valid, input logic m_w_ready,
 output logic [255:0] m_w_data, output logic [31:0] m_w_strb, output logic m_w_last,
 input logic m_b_valid, output logic m_b_ready, input logic [1:0] m_b_resp, m_b_id,
 output logic busy, protocol_error, fault_now
);
 logic aw_seen, last_seen, w_seen;
 // Transparent irrevocable forward channels. The caller must block new jobs
 // and successful completion after error. A bounded already-started job may
 // continue writes; all its output is invalid. Keep offered AW/W until accepted.
 assign m_aw_valid=u_aw_valid && !reset;
 assign u_aw_ready=m_aw_ready && !reset;
 assign m_aw_address=u_aw_address; assign m_aw_len=u_aw_len;
 assign m_aw_size=u_aw_size; assign m_aw_burst=u_aw_burst; assign m_aw_id=2'd0;
 assign m_w_valid=u_w_valid && !reset; assign u_w_ready=m_w_ready && !reset;
 assign m_w_data=u_w_data; assign m_w_strb=u_w_strb; assign m_w_last=u_w_last;
 wire aw_fire=m_aw_valid && m_aw_ready;
 wire last_fire=m_w_valid && m_w_ready && m_w_last;
 wire owned=(aw_seen || aw_fire) && (last_seen || last_fire);
 wire response_owned=owned && m_b_id==2'd0;
 assign u_b_valid=!reset && m_b_valid && response_owned;
 assign u_b_resp=m_b_resp;
 assign m_b_ready=!reset && (response_owned ? u_b_ready : 1'b1);
 assign fault_now=!reset && m_b_valid && m_b_ready && !response_owned;
 assign busy=aw_seen || w_seen || last_seen || u_aw_valid || u_w_valid;
 always_ff @(posedge clk) begin
  if(reset) begin aw_seen<=0;last_seen<=0;w_seen<=0;protocol_error<=0;end
  else begin
   if(aw_fire) aw_seen<=1;
   if(m_w_valid && m_w_ready) w_seen<=1;
   if(last_fire) last_seen<=1;
   if(fault_now || (aw_fire && aw_seen) || (last_fire && last_seen)) protocol_error<=1;
   // An unexpected response never retires the real transaction. A later
   // legitimate response may still drain after error, but aggregate DONE is gated.
   if(m_b_valid && m_b_ready && response_owned) begin aw_seen<=0;last_seen<=0;w_seen<=0;end
  end
 end
endmodule
