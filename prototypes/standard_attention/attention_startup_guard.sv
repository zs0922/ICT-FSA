// Startup sequencer for the unreset PE link pipeline. Hold the external control
// ingress closed while ready=0. After synchronous reset releases, provide 96
// complete DUT-clock rising edges with flush=1, then permit new jobs.
// This does not drain external AXI and does not make a local runtime reset safe.
// Reset must be coordinated with the core/fabric, or taken only when quiescent.
module attention_startup_guard (
 input logic clk, reset,
 output logic flush, ready
);
 logic [6:0] elapsed;
 logic initialized;
 assign ready=initialized && !reset;
 assign flush=!ready;
 always_ff @(posedge clk) begin
   if(reset) begin elapsed<=7'd0;initialized<=0;end
   else if(!initialized) begin
     if(elapsed==7'd95) initialized<=1;
     else elapsed<=elapsed+7'd1;
   end
 end
endmodule
