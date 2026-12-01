// Isolated AXI4-Lite32 descriptor mailbox. Offsets are local to a 256-byte
// SA01 page (board mapping supplied externally). MET1 is an optional extension
// of this page; descriptor ABI and arithmetic behavior remain unchanged.
// AW and W are buffered independently; each paired write has exactly one
// commit point and one response, irrespective of B backpressure.
// No software reset/cancellation: reset requires coordinated core/bus reset.
module attention_mmio (
 input logic clk, reset,
 input logic s_aw_valid, output logic s_aw_ready,
 input logic [7:0] s_aw_address,
 input logic s_w_valid, output logic s_w_ready,
 input logic [31:0] s_w_data, input logic [3:0] s_w_strb,
 output logic s_b_valid, input logic s_b_ready, output logic [1:0] s_b_resp,
 input logic s_ar_valid, output logic s_ar_ready,
 input logic [7:0] s_ar_address,
 output logic s_r_valid, input logic s_r_ready,
 output logic [31:0] s_r_data, output logic [1:0] s_r_resp,
 output logic desc_valid, input logic desc_ready,
 input logic core_busy, core_error, core_done,
 input logic [31:0] core_done_job_id,
 output logic [7:0] head_dim, value_dim,
 output logic fresh, last_tile, causal,
 output logic [31:0] query_base, query_end, key_base, kv_length,
 output logic [63:0] qk_address, value_address, output_address,
 output logic [63:0] memory_base, memory_limit, q_identity,
 output logic [31:0] job_id, context_id,
 output logic metrics_start, metrics_stop,
 output logic [6:0] metrics_index,
 input logic [63:0] metrics_value,
 input logic metrics_running, metrics_valid, metrics_overflow,
 input logic metrics_fault, metrics_partial,
 input logic [31:0] metrics_epoch
);
 logic aw_held,w_held;
 logic [7:0] aw_address;
 logic [31:0] w_data;
 logic [3:0] w_strb;
 logic [31:0] shadow [0:25];
 logic [31:0] snapshot [0:25];
 logic pending,active,done,error;
 logic [31:0] submitted_job_id,completed_job_id,error_code;
 logic malformed_shadow;
 wire desc_fire=desc_valid && desc_ready;
 wire occupied=pending || active || core_busy;
 // Control actions never race an incoming core event into another job.
 wire control_blocked=occupied || done || error || core_error || core_done;
 wire write_commit=aw_held && w_held && !s_b_valid;
 wire [31:0] status_word={28'd0,(error || core_error),done,pending,occupied};
 wire metrics_command=write_commit && aw_address==8'h2c && w_strb==4'hf;
 // Commands take effect at the paired AXI write commit, never on AW or W alone.
 assign metrics_start=!reset && metrics_command && w_data==32'd1 &&
                      !metrics_running && !control_blocked;
 assign metrics_stop=!reset && metrics_command && w_data==32'd2 && metrics_running;
 assign s_aw_ready=!reset && !aw_held && !s_b_valid;
 assign s_w_ready=!reset && !w_held && !s_b_valid;
 assign s_ar_ready=!reset && !s_r_valid;
 assign desc_valid=pending && !reset;
 assign head_dim=snapshot[0][7:0];
 assign value_dim=snapshot[1][7:0];
 assign fresh=snapshot[2][0];
 assign last_tile=snapshot[2][1];
 assign causal=snapshot[2][2];
 assign query_base=snapshot[3];
 assign query_end=snapshot[4];
 assign key_base=snapshot[5];
 assign kv_length=snapshot[6];
 assign qk_address={snapshot[8],snapshot[7]};
 assign value_address={snapshot[10],snapshot[9]};
 assign output_address={snapshot[12],snapshot[11]};
 assign memory_base={snapshot[14],snapshot[13]};
 assign memory_limit={snapshot[16],snapshot[15]};
 assign q_identity={snapshot[18],snapshot[17]};
 assign job_id=snapshot[19];
 assign context_id=snapshot[20];
 always_comb begin
   // Do not silently truncate user fields when mapping into narrower RTL.
   // Numeric dimensions/address/causal semantics remain the core's checks.
   malformed_shadow=(|shadow[0][31:8]) || (|shadow[1][31:8]) || (|shadow[2][31:3]);
   for(integer i=21;i<26;i=i+1) malformed_shadow=malformed_shadow || (|shadow[i]);
 end
 always_ff @(posedge clk) begin
   if(reset) begin
     aw_held<=0;w_held<=0;aw_address<=0;w_data<=0;w_strb<=0;
     s_b_valid<=0;s_b_resp<=0;s_r_valid<=0;s_r_data<=0;s_r_resp<=0;
     pending<=0;active<=0;done<=0;error<=0;error_code<=0;
     submitted_job_id<=0;completed_job_id<=0;
     metrics_index<=0;
     for(integer i=0;i<26;i=i+1) begin shadow[i]<=0;snapshot[i]<=0;end
   end else begin
     if(s_aw_valid && s_aw_ready) begin aw_held<=1;aw_address<=s_aw_address;end
     if(s_w_valid && s_w_ready) begin w_held<=1;w_data<=s_w_data;w_strb<=s_w_strb;end
     if(s_b_valid && s_b_ready) s_b_valid<=0;
     if(s_r_valid && s_r_ready) s_r_valid<=0;
     if(s_ar_valid && s_ar_ready) begin
       // Read snapshots are held stable until R handshake; reads have no
       // event-clearing side effects, including STATUS and completed ID.
       s_r_valid<=1;s_r_resp<=0;s_r_data<=0;
       if(s_ar_address[1:0]!=0) s_r_resp<=2'b10;
       else if(s_ar_address>=8'h80 && s_ar_address<=8'he4)
         s_r_data<=shadow[s_ar_address[6:2]];
       else case(s_ar_address)
         8'h00:s_r_data<=32'h53413031;
         8'h04:s_r_data<=32'd1;
         8'h08:s_r_data<=status_word;
         8'h0c:s_r_data<=0;
         8'h10:s_r_data<=submitted_job_id;
         8'h14:s_r_data<=completed_job_id;
         8'h18:s_r_data<=error_code;
         8'h20:s_r_data<=32'h4d455431;
         8'h24:s_r_data<=32'd1;
         8'h28:s_r_data<={27'd0,metrics_partial,metrics_fault,metrics_overflow,metrics_valid,metrics_running};
         8'h2c:s_r_data<=0;
         8'h30:s_r_data<={25'd0,metrics_index};
         8'h34:begin
           if(metrics_running || !metrics_valid) s_r_resp<=2'b10;
           else s_r_data<=metrics_value[31:0];
         end
         8'h38:begin
           if(metrics_running || !metrics_valid) s_r_resp<=2'b10;
           else s_r_data<=metrics_value[63:32];
         end
         8'h3c:s_r_data<=32'd72;
         8'h40:s_r_data<=metrics_epoch;
         default:s_r_resp<=2'b10;
       endcase
     end
     if(write_commit) begin
       aw_held<=0;w_held<=0;s_b_valid<=1;s_b_resp<=0;
       if(aw_address[1:0]!=0) s_b_resp<=2'b10;
       else if(aw_address>=8'h80 && aw_address<=8'he4) begin
         if(control_blocked) s_b_resp<=2'b10;
         else for(integer byte_index=0;byte_index<4;byte_index=byte_index+1)
           if(w_strb[byte_index])
             shadow[aw_address[6:2]][byte_index*8+:8]<=w_data[byte_index*8+:8];
       end else if(aw_address==8'h0c && w_strb==4'hf) begin
         if(w_data==32'd1) begin
           if(control_blocked || malformed_shadow) s_b_resp<=2'b10;
           else begin
             for(integer i=0;i<26;i=i+1) snapshot[i]<=shadow[i];
             submitted_job_id<=shadow[19];pending<=1;
           end
         end else if(w_data==32'd2) begin
           // ACK is not a cancellation or fault reset. A core/local fault
           // is sticky until coordinated reset, even if core_error drops.
           if(occupied || !done || error || core_error || core_done) s_b_resp<=2'b10;
           else done<=0;
         end else s_b_resp<=2'b10;
       end else if(aw_address==8'h2c && w_strb==4'hf) begin
         if(!metrics_start && !metrics_stop) s_b_resp<=2'b10;
       end else if(aw_address==8'h30 && w_strb==4'hf) begin
         if(w_data>=32'd72) s_b_resp<=2'b10;
         else metrics_index<=w_data[6:0];
       end else s_b_resp<=2'b10;
     end
     if(desc_fire) begin pending<=0;active<=1;end
     // Faults take priority over completion. Accept same-cycle desc/done
     // only after a real descriptor handshake, never merely a START write.
     if(core_error) begin
       if(!error) error_code<=32'd1;
       error<=1;
     end else if(core_done && !error) begin
       if(!(active || desc_fire)) begin error<=1;error_code<=32'd2;end
       else if(core_done_job_id!=snapshot[19]) begin error<=1;error_code<=32'd3;end
       else begin active<=0;done<=1;completed_job_id<=core_done_job_id;end
     end
   end
 end
endmodule
