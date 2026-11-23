// Isolated two-reader AXI256 arbiter. These local IDs (0=QK, 1=V) are
// not the production DMA/IFETCH IDs and require separate crossbar allocation.
// Each upstream reader may have one booked burst, including a buffered AR.
// Reset requires bus quiescence or a coordinated reset of the AXI fabric.
module attention_shared_read (
 input logic clk, reset,
 input logic [1:0] u_ar_valid,
 output logic [1:0] u_ar_ready,
 input logic [63:0] u_ar_address [0:1],
 input logic [7:0] u_ar_len [0:1],
 input logic [2:0] u_ar_size [0:1],
 input logic [1:0] u_ar_burst [0:1],
 output logic [1:0] u_r_valid,
 input logic [1:0] u_r_ready,
 output logic [255:0] u_r_data [0:1],
 output logic [1:0] u_r_resp [0:1],
 output logic [1:0] u_r_last,
 output logic m_ar_valid,
 input logic m_ar_ready,
 output logic [63:0] m_ar_address,
 output logic [7:0] m_ar_len,
 output logic [2:0] m_ar_size,
 output logic [1:0] m_ar_burst, m_ar_id,
 input logic m_r_valid,
 output logic m_r_ready,
 input logic [255:0] m_r_data,
 input logic [1:0] m_r_resp, m_r_id,
 input logic m_r_last,
 output logic protocol_error, busy, fault_now
);
 logic held, held_owner, next_owner;
 logic [1:0] booked, issued;
 logic [63:0] held_address;
 logic [7:0] held_len;
 logic [2:0] held_size;
 logic [1:0] held_burst;
 logic selected, selection_valid;
 wire ar_fire=m_ar_valid && m_ar_ready;
 wire known_rid=!m_r_id[1];
 // AXI permits a response in the same cycle its AR handshakes.
 wire response_owned=known_rid && (issued[m_r_id[0]] ||
   (ar_fire && held_owner==m_r_id[0]));
 wire r_fire=m_r_valid && m_r_ready;
 wire local_ar_fire=|(u_ar_valid & u_ar_ready);
 assign m_ar_valid=held && !reset;
 assign m_ar_address=held_address;
 assign m_ar_len=held_len;
 assign m_ar_size=held_size;
 assign m_ar_burst=held_burst;
 assign m_ar_id={1'b0,held_owner};
 assign busy=held || (|booked);
 // Expose rejection on its handshake cycle so wrappers cannot publish a
 // simultaneous job completion before the registered sticky fault arrives.
 assign fault_now=!reset && r_fire && !response_owned;
 always_comb begin
   // A held AR is irrevocable. Do not replace it in its acceptance cycle;
   // the single-entry buffer deliberately adds a bubble between requests.
   selection_valid=0;
   selected=next_owner;
   u_ar_ready=0;
   if(!reset && !protocol_error && !held) begin
     if(u_ar_valid[next_owner] && !booked[next_owner]) begin
       selection_valid=1;
       selected=next_owner;
     end else if(u_ar_valid[!next_owner] && !booked[!next_owner]) begin
       selection_valid=1;
       selected=!next_owner;
     end
     if(selection_valid) u_ar_ready[selected]=1;
   end
   u_r_valid=0;
   u_r_last=0;
   for(integer i=0;i<2;i=i+1) begin
     u_r_data[i]=m_r_data;
     u_r_resp[i]=m_r_resp;
   end
   m_r_ready=0;
   if(!reset) begin
     if(response_owned) begin
       u_r_valid[m_r_id[0]]=m_r_valid;
       u_r_last[m_r_id[0]]=m_r_last;
       m_r_ready=u_r_ready[m_r_id[0]];
     end else begin
       // Consume unknown/unissued traffic without misdirecting it. Legal
       // already-issued responses remain drainable after the sticky fault.
       m_r_ready=1;
     end
   end
 end
 always_ff @(posedge clk) begin
   if(reset) begin
     held<=0;held_owner<=0;next_owner<=0;booked<=0;issued<=0;
     held_address<=0;held_len<=0;held_size<=0;held_burst<=0;
     protocol_error<=0;
   end else begin
     if(local_ar_fire) begin
       held<=1;held_owner<=selected;next_owner<=!selected;
       held_address<=u_ar_address[selected];held_len<=u_ar_len[selected];
       held_size<=u_ar_size[selected];held_burst<=u_ar_burst[selected];
       booked[selected]<=1;
     end
     if(ar_fire) begin
       held<=0;
       issued[held_owner]<=1;
     end
     if(r_fire) begin
       if(!response_owned) protocol_error<=1;
       else if(m_r_last) begin
         // The reader checks beat counts, RRESP and malformed RLAST. Do not
         // synthesize RLAST or cut off a late-last response stream here.
         issued[m_r_id[0]]<=0;
         booked[m_r_id[0]]<=0;
       end
     end
   end
 end
endmodule
