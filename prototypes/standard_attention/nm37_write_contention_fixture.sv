// TEST ONLY. One outstanding synthetic write and one slave write owner at a time.
module nm37_write_contention_fixture(
 input logic clk,reset,enable,
 output logic xd_aw_valid,input logic xd_aw_ready,
 output logic [3:0] xd_aw_id,output logic xd_echo,
 output logic xd_w_valid,input logic xd_w_ready,
 output logic [255:0] xd_w_data,
 input logic xd_b_valid,output logic xd_b_ready,
 input logic [3:0] xd_b_id,input logic [1:0] xd_b_resp,input logic xd_b_echo,
 input logic mem_aw_valid,output logic mem_aw_ready,
 input logic [4:0] mem_aw_id,input logic [33:0] mem_aw_addr,input logic [7:0] mem_aw_len,
 input logic mem_w_valid,output logic mem_w_ready,
 input logic [255:0] mem_w_data,input logic [31:0] mem_w_strb,input logic mem_w_last,
 output logic mem_b_valid,input logic mem_b_ready,
 output logic [4:0] mem_b_id,output logic [1:0] mem_b_resp,
 output logic host_aw_valid,input logic host_aw_ready,
 output logic host_w_valid,input logic host_w_ready,
 input logic host_b_valid,output logic host_b_ready,
 input logic [1:0] host_b_id,host_b_resp,
 output logic done,output logic overlap
);
 logic sent_aw,sent_w,owned,owner_attn,wdone;
 logic [3:0] seq;logic [4:0] saved_id;logic [7:0] cycle,beats,left;
 assign xd_aw_valid=enable&&!sent_aw;
 assign xd_w_valid=enable&&!sent_w;
 assign xd_aw_id=seq;assign xd_echo=seq[0];
 assign xd_w_data={8{32'hdef00000|{28'b0,seq}}};
 assign xd_b_ready=cycle[1:0]!=0;
 assign host_aw_valid=!owned&&mem_aw_valid&&mem_aw_id[4];
 assign mem_aw_ready=!owned&&(mem_aw_id[4]?host_aw_ready:cycle[1:0]!=0);
 assign host_w_valid=owned&&owner_attn&&!wdone&&mem_w_valid;
 assign mem_w_ready=owned&&!wdone&&(owner_attn?host_w_ready:cycle[1:0]!=0);
 assign mem_b_valid=owned&&wdone&&(owner_attn?host_b_valid:1'b1);
 assign mem_b_id=owner_attn?{3'b100,host_b_id}:saved_id;
 assign mem_b_resp=owner_attn?host_b_resp:2'b0;
 assign host_b_ready=owned&&wdone&&owner_attn&&mem_b_ready;
 assign done=xd_b_valid&&xd_b_ready;
 assign overlap=xd_aw_valid&&host_aw_valid;
 always_ff @(posedge clk)begin
  if(reset)begin sent_aw<=0;sent_w<=0;owned<=0;owner_attn<=0;wdone<=0;seq<=0;cycle<=0;saved_id<=0;beats<=0;left<=0;end
  else begin
   cycle<=cycle+1'b1;
   if(xd_aw_valid&&xd_aw_ready)sent_aw<=1;
   if(xd_w_valid&&xd_w_ready)sent_w<=1;
   if(mem_aw_valid&&mem_aw_ready)begin
    assert(!owned);owned<=1;owner_attn<=mem_aw_id[4];saved_id<=mem_aw_id;wdone<=0;beats<=0;left<=mem_aw_len;
    if(!mem_aw_id[4])assert(mem_aw_addr==34'h0f001000&&mem_aw_len==0);
   end
   if(mem_w_valid&&mem_w_ready)begin
    assert(owned&&!wdone);assert(mem_w_last==(left==0));assert(mem_w_strb==32'hffffffff);
    if(!owner_attn)assert(mem_w_data=={8{32'hdef00000|{28'b0,saved_id[3:0]}}});
    beats<=beats+1'b1;left<=left-1'b1;if(mem_w_last)wdone<=1;
   end
   if(mem_b_valid&&mem_b_ready)begin owned<=0;wdone<=0;end
   if(xd_b_valid)begin
    assert(sent_aw&&sent_w);assert(xd_b_id==seq&&xd_b_resp==0&&xd_b_echo==seq[0]);
    if(xd_b_ready)begin sent_aw<=0;sent_w<=0;seq<=seq+1'b1;end
   end
  end
 end
endmodule
