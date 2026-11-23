// TEST ONLY: XDMA-side single-beat reads and a shared-memory response fixture.
// It competes on the actual xbar/yanker/gate; it is not an XDMA vendor model.
module nm37_read_contention_fixture(
 input logic clk,reset,enable,
 output logic xd_ar_valid, input logic xd_ar_ready,
 output logic [3:0] xd_ar_id, output logic xd_echo,
 input logic xd_r_valid, output logic xd_r_ready,
 input logic [3:0] xd_r_id, input logic [255:0] xd_r_data,
 input logic [1:0] xd_r_resp,input logic xd_r_last,xd_r_echo,
 input logic mem_ar_valid,output logic mem_ar_ready,
 input logic [4:0] mem_ar_id,input logic [33:0] mem_ar_addr,
 input logic [7:0] mem_ar_len,
 output logic mem_r_valid,input logic mem_r_ready,
 output logic [4:0] mem_r_id,output logic [255:0] mem_r_data,
 output logic [1:0] mem_r_resp,output logic mem_r_last,
 output logic host_ar_valid,input logic host_ar_ready,
 input logic host_r_valid,output logic host_r_ready,
 input logic [1:0] host_r_id,host_r_resp,
 input logic [255:0] host_r_data,input logic host_r_last,
 output logic done,output logic overlap
);
 logic outstanding,pending;logic [3:0] seq,saved_id;
 logic [7:0] cycle;logic [1:0] held,choice;
 assign xd_ar_valid=enable&&!outstanding;
 assign xd_ar_id=seq;assign xd_echo=seq[0];
 assign xd_r_ready=cycle[1:0]!=0;
 assign host_ar_valid=mem_ar_valid&&mem_ar_id[4];
 assign mem_ar_ready=mem_ar_id[4]?host_ar_ready:(!pending&&cycle[1:0]!=0);
 assign overlap=xd_ar_valid&&host_ar_valid;
 assign done=xd_r_valid&&xd_r_ready;
 always_comb begin
  choice=held;
  if(held==0) begin
   if(pending) choice=2;
   else if(host_r_valid) choice=1;
  end
  mem_r_valid=choice==2?pending:(choice==1&&host_r_valid);
  mem_r_id=choice==2?{1'b0,saved_id}:{3'b100,host_r_id};
  mem_r_data=choice==2?{8{32'habc00000|{28'b0,saved_id}}}:host_r_data;
  mem_r_resp=choice==2?2'b0:host_r_resp;
  mem_r_last=choice==2?1'b1:host_r_last;
 end
 assign host_r_ready=choice==1&&mem_r_ready;
 always_ff @(posedge clk) begin
  if(reset)begin outstanding<=0;pending<=0;seq<=0;cycle<=0;held<=0;saved_id<=0;end
  else begin
   cycle<=cycle+1'b1;
   if(mem_r_valid) held<=mem_r_ready?2'b0:choice;
   if(xd_ar_valid&&xd_ar_ready)outstanding<=1;
   if(mem_ar_valid&&mem_ar_ready&&!mem_ar_id[4])begin
    assert(!pending);assert(mem_ar_addr==34'h0f000000&&mem_ar_len==0);
    pending<=1;saved_id<=mem_ar_id[3:0];
   end
   if(mem_r_valid&&mem_r_ready&&choice==2)pending<=0;
   if(xd_r_valid)begin
    assert(outstanding);assert(xd_r_id==seq&&xd_r_resp==0&&xd_r_last&&xd_r_echo==seq[0]);
    assert(xd_r_data=={8{32'habc00000|{28'b0,seq}}});
    if(xd_r_ready)begin outstanding<=0;seq<=seq+1'b1;end
   end
  end
 end
endmodule
