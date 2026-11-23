// Actual direct-drive mesh with aligned capture and real FP32 slice addition.
// Hold flush while sending 96 invalid cycles after reset to drain unreset mesh links.
// Standalone capture integration: real EasyFloat IEEE FP32 FMA(a,1,b).
// One elastic result register per lane; reset flushes all pending results.
module mesh_score_capture (
 input logic clk, reset, flush,
 input logic [15:0] pe_valid,
 input logic [8:0] pe_ctrl [0:15],
 input logic [15:0] pe_data [0:15],
 input logic begin_valid,
 output logic begin_ready,
 input logic [3:0] slices,
 input logic reserve_valid,
 output logic reserve_ready,
 output logic [15:0] aligned_valid, raw_valid,
 output logic [511:0] aligned_bits, raw_bits,
 input logic [15:0] request_enable, response_enable,
 output logic [15:0] accepted_add,
 output logic out_valid,
 input logic out_ready,
 output logic [511:0] out_bits,
 output logic [3:0] out_index,
 output logic protocol_error
);
 logic [15:0] add_valid, add_ready, sum_valid, sum_ready;
 logic [511:0] add_a, add_b, sum_bits, add_result;
 logic capture_error, alignment_error, bank_begin_ready, bank_reserve_ready;
 wire capture_valid = (&aligned_valid) && !flush;
 wire [511:0] capture_bits = aligned_bits;
 score_capture capture(.begin_valid(begin_valid && !flush),
   .reserve_valid(reserve_valid && !flush),.begin_ready(bank_begin_ready),
   .reserve_ready(bank_reserve_ready),.protocol_error(capture_error),.*);
 assign begin_ready = bank_begin_ready && !flush;
 assign reserve_ready = bank_reserve_ready && !flush;
 assign protocol_error = capture_error || alignment_error;
 always_ff @(posedge clk) begin
   if(reset) alignment_error <= 0;
   else if(!flush && (|aligned_valid) && !(&aligned_valid)) alignment_error <= 1;
 end
 MeshCaptureParts parts(.clock(clk),.reset(reset),.io_pe_valid(pe_valid),
   .io_aligned_valid(aligned_valid),.io_raw_valid(raw_valid),
   .io_pe_ctrl_0(pe_ctrl[0]),
   .io_pe_data_0(pe_data[0]),
   .io_aligned_bits_0(aligned_bits[0+:32]),
   .io_raw_bits_0(raw_bits[0+:32]),
   .io_add_a_0(add_a[0+:32]),
   .io_add_b_0(add_b[0+:32]),
   .io_add_result_0(add_result[0+:32]),
   .io_pe_ctrl_1(pe_ctrl[1]),
   .io_pe_data_1(pe_data[1]),
   .io_aligned_bits_1(aligned_bits[32+:32]),
   .io_raw_bits_1(raw_bits[32+:32]),
   .io_add_a_1(add_a[32+:32]),
   .io_add_b_1(add_b[32+:32]),
   .io_add_result_1(add_result[32+:32]),
   .io_pe_ctrl_2(pe_ctrl[2]),
   .io_pe_data_2(pe_data[2]),
   .io_aligned_bits_2(aligned_bits[64+:32]),
   .io_raw_bits_2(raw_bits[64+:32]),
   .io_add_a_2(add_a[64+:32]),
   .io_add_b_2(add_b[64+:32]),
   .io_add_result_2(add_result[64+:32]),
   .io_pe_ctrl_3(pe_ctrl[3]),
   .io_pe_data_3(pe_data[3]),
   .io_aligned_bits_3(aligned_bits[96+:32]),
   .io_raw_bits_3(raw_bits[96+:32]),
   .io_add_a_3(add_a[96+:32]),
   .io_add_b_3(add_b[96+:32]),
   .io_add_result_3(add_result[96+:32]),
   .io_pe_ctrl_4(pe_ctrl[4]),
   .io_pe_data_4(pe_data[4]),
   .io_aligned_bits_4(aligned_bits[128+:32]),
   .io_raw_bits_4(raw_bits[128+:32]),
   .io_add_a_4(add_a[128+:32]),
   .io_add_b_4(add_b[128+:32]),
   .io_add_result_4(add_result[128+:32]),
   .io_pe_ctrl_5(pe_ctrl[5]),
   .io_pe_data_5(pe_data[5]),
   .io_aligned_bits_5(aligned_bits[160+:32]),
   .io_raw_bits_5(raw_bits[160+:32]),
   .io_add_a_5(add_a[160+:32]),
   .io_add_b_5(add_b[160+:32]),
   .io_add_result_5(add_result[160+:32]),
   .io_pe_ctrl_6(pe_ctrl[6]),
   .io_pe_data_6(pe_data[6]),
   .io_aligned_bits_6(aligned_bits[192+:32]),
   .io_raw_bits_6(raw_bits[192+:32]),
   .io_add_a_6(add_a[192+:32]),
   .io_add_b_6(add_b[192+:32]),
   .io_add_result_6(add_result[192+:32]),
   .io_pe_ctrl_7(pe_ctrl[7]),
   .io_pe_data_7(pe_data[7]),
   .io_aligned_bits_7(aligned_bits[224+:32]),
   .io_raw_bits_7(raw_bits[224+:32]),
   .io_add_a_7(add_a[224+:32]),
   .io_add_b_7(add_b[224+:32]),
   .io_add_result_7(add_result[224+:32]),
   .io_pe_ctrl_8(pe_ctrl[8]),
   .io_pe_data_8(pe_data[8]),
   .io_aligned_bits_8(aligned_bits[256+:32]),
   .io_raw_bits_8(raw_bits[256+:32]),
   .io_add_a_8(add_a[256+:32]),
   .io_add_b_8(add_b[256+:32]),
   .io_add_result_8(add_result[256+:32]),
   .io_pe_ctrl_9(pe_ctrl[9]),
   .io_pe_data_9(pe_data[9]),
   .io_aligned_bits_9(aligned_bits[288+:32]),
   .io_raw_bits_9(raw_bits[288+:32]),
   .io_add_a_9(add_a[288+:32]),
   .io_add_b_9(add_b[288+:32]),
   .io_add_result_9(add_result[288+:32]),
   .io_pe_ctrl_10(pe_ctrl[10]),
   .io_pe_data_10(pe_data[10]),
   .io_aligned_bits_10(aligned_bits[320+:32]),
   .io_raw_bits_10(raw_bits[320+:32]),
   .io_add_a_10(add_a[320+:32]),
   .io_add_b_10(add_b[320+:32]),
   .io_add_result_10(add_result[320+:32]),
   .io_pe_ctrl_11(pe_ctrl[11]),
   .io_pe_data_11(pe_data[11]),
   .io_aligned_bits_11(aligned_bits[352+:32]),
   .io_raw_bits_11(raw_bits[352+:32]),
   .io_add_a_11(add_a[352+:32]),
   .io_add_b_11(add_b[352+:32]),
   .io_add_result_11(add_result[352+:32]),
   .io_pe_ctrl_12(pe_ctrl[12]),
   .io_pe_data_12(pe_data[12]),
   .io_aligned_bits_12(aligned_bits[384+:32]),
   .io_raw_bits_12(raw_bits[384+:32]),
   .io_add_a_12(add_a[384+:32]),
   .io_add_b_12(add_b[384+:32]),
   .io_add_result_12(add_result[384+:32]),
   .io_pe_ctrl_13(pe_ctrl[13]),
   .io_pe_data_13(pe_data[13]),
   .io_aligned_bits_13(aligned_bits[416+:32]),
   .io_raw_bits_13(raw_bits[416+:32]),
   .io_add_a_13(add_a[416+:32]),
   .io_add_b_13(add_b[416+:32]),
   .io_add_result_13(add_result[416+:32]),
   .io_pe_ctrl_14(pe_ctrl[14]),
   .io_pe_data_14(pe_data[14]),
   .io_aligned_bits_14(aligned_bits[448+:32]),
   .io_raw_bits_14(raw_bits[448+:32]),
   .io_add_a_14(add_a[448+:32]),
   .io_add_b_14(add_b[448+:32]),
   .io_add_result_14(add_result[448+:32]),
   .io_pe_ctrl_15(pe_ctrl[15]),
   .io_pe_data_15(pe_data[15]),
   .io_aligned_bits_15(aligned_bits[480+:32]),
   .io_raw_bits_15(raw_bits[480+:32]),
   .io_add_a_15(add_a[480+:32]),
   .io_add_b_15(add_b[480+:32]),
   .io_add_result_15(add_result[480+:32]));

 for(genvar i=0;i<16;i++) begin: arithmetic
   logic full;
   logic [31:0] held;
   assign add_ready[i] = !reset && request_enable[i] && (!full || (sum_ready[i] && response_enable[i]));
   assign accepted_add[i] = add_valid[i] && add_ready[i];
   assign sum_valid[i] = full && response_enable[i] && !reset;
   assign sum_bits[32*i+:32] = held;
   always_ff @(posedge clk) begin
     if(reset) full <= 0;
     else begin
       if(sum_valid[i] && sum_ready[i]) full <= 0;
       if(accepted_add[i]) begin held <= add_result[32*i+:32]; full <= 1; end
     end
   end
 end
endmodule
