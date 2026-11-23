// Prototype: production controller/SRAM/input delay/mesh plus banked FP32 scores.
// Explicit reset+96-invalid-cycle flush is required; flush is not runtime pause.
module controller_score_capture (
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
 logic [511:0] operand_a, operand_b;
 logic capture_error, alignment_error;
 logic bank_begin_ready, bank_reserve_ready;
 logic parts_cmd_ready, parts_write_ready;
 logic tile_active, credit, wave_pending;
 logic [3:0] issued_slices, slice_count, captured_beats;
 wire capture_valid = (&aligned_valid) && !flush;
 wire [511:0] capture_bits = aligned_bits;
 assign busy = tile_active || ctrl_busy || wave_pending || credit;
 wire begin_gate = !busy && !flush;
 wire reserve_gate = tile_active && !credit && !wave_pending && !flush;
 wire command_gate = tile_active && !wave_pending && issued_slices < slice_count
                     && (!cmd_dot || credit) && !flush;
 assign begin_ready = bank_begin_ready && begin_gate;
 assign reserve_ready = bank_reserve_ready && reserve_gate;
 assign cmd_ready = parts_cmd_ready && command_gate;
 assign write_ready = parts_write_ready && !busy && !flush;
 score_capture capture(.begin_valid(begin_valid && begin_gate),
   .reserve_valid(reserve_valid && reserve_gate),.begin_ready(bank_begin_ready),
   .reserve_ready(bank_reserve_ready),.protocol_error(capture_error),.*);
 assign protocol_error = capture_error || alignment_error;
 always_ff @(posedge clk) begin
   if(reset) begin
     alignment_error <= 0; tile_active <= 0; credit <= 0; wave_pending <= 0;
     issued_slices <= 0; slice_count <= 0; captured_beats <= 0;
   end else begin
     if(!flush && (|aligned_valid) && !(&aligned_valid)) alignment_error <= 1;
     if(begin_valid && begin_ready) begin
       tile_active <= 1; issued_slices <= 0; slice_count <= slices;
     end
     if(reserve_valid && reserve_ready) credit <= 1;
     if(cmd_valid && cmd_ready && cmd_dot) begin
       credit <= 0; wave_pending <= 1; captured_beats <= 0;
       issued_slices <= issued_slices + 1;
     end
     if(capture_valid) begin
       if(!wave_pending) alignment_error <= 1;
       if(captured_beats == 15) wave_pending <= 0;
       else captured_beats <= captured_beats + 1;
     end
     if(out_valid && out_ready && out_index == 15) tile_active <= 0;
   end
 end
 ControllerScoreParts parts(.clock(clk),.reset(reset),
   .io_cmd_valid(cmd_valid && command_gate),.io_cmd_ready(parts_cmd_ready),
   .io_cmd_dot(cmd_dot),.io_cmd_addr(cmd_addr),
   .io_write_valid(write_valid && !busy && !flush),.io_write_ready(parts_write_ready),
   .io_write_addr(write_addr),.io_ctrl_busy(ctrl_busy),
   .io_read_valid(read_valid),.io_read_addr(read_addr),.io_pe_valid(pe_valid),
   .io_aligned_valid(aligned_valid),.io_score_valid(raw_valid),.io_cycle(),
   .io_write_data_0(write_data[0]),
   .io_read_data_0(read_data[0]),
   .io_pe_ctrl_0(pe_ctrl[0]),
   .io_pe_data_0(pe_data[0]),
   .io_aligned_bits_0(aligned_bits[0+:32]),
   .io_score_bits_0(raw_bits[0+:32]),
   .io_add_a_0(operand_a[0+:32]),
   .io_add_b_0(operand_b[0+:32]),
   .io_add_result_0(add_result[0+:32]),
   .io_write_data_1(write_data[1]),
   .io_read_data_1(read_data[1]),
   .io_pe_ctrl_1(pe_ctrl[1]),
   .io_pe_data_1(pe_data[1]),
   .io_aligned_bits_1(aligned_bits[32+:32]),
   .io_score_bits_1(raw_bits[32+:32]),
   .io_add_a_1(operand_a[32+:32]),
   .io_add_b_1(operand_b[32+:32]),
   .io_add_result_1(add_result[32+:32]),
   .io_write_data_2(write_data[2]),
   .io_read_data_2(read_data[2]),
   .io_pe_ctrl_2(pe_ctrl[2]),
   .io_pe_data_2(pe_data[2]),
   .io_aligned_bits_2(aligned_bits[64+:32]),
   .io_score_bits_2(raw_bits[64+:32]),
   .io_add_a_2(operand_a[64+:32]),
   .io_add_b_2(operand_b[64+:32]),
   .io_add_result_2(add_result[64+:32]),
   .io_write_data_3(write_data[3]),
   .io_read_data_3(read_data[3]),
   .io_pe_ctrl_3(pe_ctrl[3]),
   .io_pe_data_3(pe_data[3]),
   .io_aligned_bits_3(aligned_bits[96+:32]),
   .io_score_bits_3(raw_bits[96+:32]),
   .io_add_a_3(operand_a[96+:32]),
   .io_add_b_3(operand_b[96+:32]),
   .io_add_result_3(add_result[96+:32]),
   .io_write_data_4(write_data[4]),
   .io_read_data_4(read_data[4]),
   .io_pe_ctrl_4(pe_ctrl[4]),
   .io_pe_data_4(pe_data[4]),
   .io_aligned_bits_4(aligned_bits[128+:32]),
   .io_score_bits_4(raw_bits[128+:32]),
   .io_add_a_4(operand_a[128+:32]),
   .io_add_b_4(operand_b[128+:32]),
   .io_add_result_4(add_result[128+:32]),
   .io_write_data_5(write_data[5]),
   .io_read_data_5(read_data[5]),
   .io_pe_ctrl_5(pe_ctrl[5]),
   .io_pe_data_5(pe_data[5]),
   .io_aligned_bits_5(aligned_bits[160+:32]),
   .io_score_bits_5(raw_bits[160+:32]),
   .io_add_a_5(operand_a[160+:32]),
   .io_add_b_5(operand_b[160+:32]),
   .io_add_result_5(add_result[160+:32]),
   .io_write_data_6(write_data[6]),
   .io_read_data_6(read_data[6]),
   .io_pe_ctrl_6(pe_ctrl[6]),
   .io_pe_data_6(pe_data[6]),
   .io_aligned_bits_6(aligned_bits[192+:32]),
   .io_score_bits_6(raw_bits[192+:32]),
   .io_add_a_6(operand_a[192+:32]),
   .io_add_b_6(operand_b[192+:32]),
   .io_add_result_6(add_result[192+:32]),
   .io_write_data_7(write_data[7]),
   .io_read_data_7(read_data[7]),
   .io_pe_ctrl_7(pe_ctrl[7]),
   .io_pe_data_7(pe_data[7]),
   .io_aligned_bits_7(aligned_bits[224+:32]),
   .io_score_bits_7(raw_bits[224+:32]),
   .io_add_a_7(operand_a[224+:32]),
   .io_add_b_7(operand_b[224+:32]),
   .io_add_result_7(add_result[224+:32]),
   .io_write_data_8(write_data[8]),
   .io_read_data_8(read_data[8]),
   .io_pe_ctrl_8(pe_ctrl[8]),
   .io_pe_data_8(pe_data[8]),
   .io_aligned_bits_8(aligned_bits[256+:32]),
   .io_score_bits_8(raw_bits[256+:32]),
   .io_add_a_8(operand_a[256+:32]),
   .io_add_b_8(operand_b[256+:32]),
   .io_add_result_8(add_result[256+:32]),
   .io_write_data_9(write_data[9]),
   .io_read_data_9(read_data[9]),
   .io_pe_ctrl_9(pe_ctrl[9]),
   .io_pe_data_9(pe_data[9]),
   .io_aligned_bits_9(aligned_bits[288+:32]),
   .io_score_bits_9(raw_bits[288+:32]),
   .io_add_a_9(operand_a[288+:32]),
   .io_add_b_9(operand_b[288+:32]),
   .io_add_result_9(add_result[288+:32]),
   .io_write_data_10(write_data[10]),
   .io_read_data_10(read_data[10]),
   .io_pe_ctrl_10(pe_ctrl[10]),
   .io_pe_data_10(pe_data[10]),
   .io_aligned_bits_10(aligned_bits[320+:32]),
   .io_score_bits_10(raw_bits[320+:32]),
   .io_add_a_10(operand_a[320+:32]),
   .io_add_b_10(operand_b[320+:32]),
   .io_add_result_10(add_result[320+:32]),
   .io_write_data_11(write_data[11]),
   .io_read_data_11(read_data[11]),
   .io_pe_ctrl_11(pe_ctrl[11]),
   .io_pe_data_11(pe_data[11]),
   .io_aligned_bits_11(aligned_bits[352+:32]),
   .io_score_bits_11(raw_bits[352+:32]),
   .io_add_a_11(operand_a[352+:32]),
   .io_add_b_11(operand_b[352+:32]),
   .io_add_result_11(add_result[352+:32]),
   .io_write_data_12(write_data[12]),
   .io_read_data_12(read_data[12]),
   .io_pe_ctrl_12(pe_ctrl[12]),
   .io_pe_data_12(pe_data[12]),
   .io_aligned_bits_12(aligned_bits[384+:32]),
   .io_score_bits_12(raw_bits[384+:32]),
   .io_add_a_12(operand_a[384+:32]),
   .io_add_b_12(operand_b[384+:32]),
   .io_add_result_12(add_result[384+:32]),
   .io_write_data_13(write_data[13]),
   .io_read_data_13(read_data[13]),
   .io_pe_ctrl_13(pe_ctrl[13]),
   .io_pe_data_13(pe_data[13]),
   .io_aligned_bits_13(aligned_bits[416+:32]),
   .io_score_bits_13(raw_bits[416+:32]),
   .io_add_a_13(operand_a[416+:32]),
   .io_add_b_13(operand_b[416+:32]),
   .io_add_result_13(add_result[416+:32]),
   .io_write_data_14(write_data[14]),
   .io_read_data_14(read_data[14]),
   .io_pe_ctrl_14(pe_ctrl[14]),
   .io_pe_data_14(pe_data[14]),
   .io_aligned_bits_14(aligned_bits[448+:32]),
   .io_score_bits_14(raw_bits[448+:32]),
   .io_add_a_14(operand_a[448+:32]),
   .io_add_b_14(operand_b[448+:32]),
   .io_add_result_14(add_result[448+:32]),
   .io_write_data_15(write_data[15]),
   .io_read_data_15(read_data[15]),
   .io_pe_ctrl_15(pe_ctrl[15]),
   .io_pe_data_15(pe_data[15]),
   .io_aligned_bits_15(aligned_bits[480+:32]),
   .io_score_bits_15(raw_bits[480+:32]),
   .io_add_a_15(operand_a[480+:32]),
   .io_add_b_15(operand_b[480+:32]),
   .io_add_result_15(add_result[480+:32]));
 // One outstanding operation per lane. Capture indexed-memory operands before
 // the two internal FMA stages; publish only after both stages have settled.
 // Reset cancels ownership, so stale arithmetic data cannot become a response.
 for(genvar i=0;i<16;i++) begin: arithmetic
   logic full, pending_add;
   logic [1:0] age;
   logic [31:0] held;
   assign add_ready[i] = !reset && request_enable[i] && !full && !pending_add;
   assign accepted_add[i] = add_valid[i] && add_ready[i];
   assign sum_valid[i] = full && response_enable[i] && !reset;
   assign sum_bits[32*i+:32] = held;
   always_ff @(posedge clk) begin
     if(reset) begin full <= 0; pending_add <= 0; age <= 0; end
     else begin
       if(sum_valid[i] && sum_ready[i]) full <= 0;
       if(accepted_add[i]) begin
         operand_a[32*i+:32] <= add_a[32*i+:32];
         operand_b[32*i+:32] <= add_b[32*i+:32];
         pending_add <= 1; age <= 0;
       end
       if(pending_add) begin
         if(age==2) begin
           held <= add_result[32*i+:32]; full <= 1; pending_add <= 0;
         end else age <= age+1;
       end
     end
   end
 end
endmodule
