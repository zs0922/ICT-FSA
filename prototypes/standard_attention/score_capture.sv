// Prototype: reserve a whole aligned 16-beat x 16-lane wavefront before launch.
// Capture has NO ready. Arithmetic downstream may stall indefinitely.
// Contract: first result arrives AFTER reserve handshake; exactly 16 valid beats.
// Descriptor slices and wavefront metadata are fixed for the active tile.
module score_capture (
 input logic clk, reset,
 input logic begin_valid,
 output logic begin_ready,
 input logic [3:0] slices,
 input logic reserve_valid,
 output logic reserve_ready,
 input logic capture_valid,
 input logic [511:0] capture_bits,
 output logic [15:0] add_valid,
 input logic [15:0] add_ready,
 output logic [511:0] add_a, add_b,
 input logic [15:0] sum_valid,
 output logic [15:0] sum_ready,
 input logic [511:0] sum_bits,
 output logic out_valid,
 input logic out_ready,
 output logic [511:0] out_bits,
 output logic [3:0] out_index,
 output logic protocol_error
);
 typedef enum logic [2:0] {IDLE, WAIT_RESERVE, CAPTURE, DRAIN, OUTPUTS} state_t;
 state_t state;
 logic [511:0] buffer_mem [0:15];
 logic [3:0] write_index, read_index, completed_slices, slice_count;
 logic [15:0] bank_begin_ready, bank_in_ready, bank_out_valid;
 logic [3:0] bank_out_index [0:15];
 wire supported = slices == 1 || slices == 4 || slices == 8;
 assign begin_ready = state==IDLE && (&bank_begin_ready) && supported && !reset;
 assign reserve_ready = state==WAIT_RESERVE && !reset;
 assign out_valid = state==OUTPUTS && (&bank_out_valid) && !reset;
 assign out_index = bank_out_index[0];
 wire feed = state==DRAIN && (&bank_in_ready) && !reset;
 for(genvar lane=0;lane<16;lane++) begin: banks
   score_tile #(.INDEX_BITS(4)) bank (
    .clk(clk), .reset(reset), .begin_valid(begin_valid && begin_ready),
    .begin_ready(bank_begin_ready[lane]), .slices(slices),
    .in_valid(feed), .in_ready(bank_in_ready[lane]),
    .in_bits(buffer_mem[read_index][32*lane+:32]),
    .add_valid(add_valid[lane]), .add_ready(add_ready[lane]),
    .add_a(add_a[32*lane+:32]), .add_b(add_b[32*lane+:32]),
    .sum_valid(sum_valid[lane]), .sum_ready(sum_ready[lane]),
    .sum_bits(sum_bits[32*lane+:32]),
    .out_valid(bank_out_valid[lane]), .out_ready(out_valid && out_ready),
    .out_bits(out_bits[32*lane+:32]), .out_index(bank_out_index[lane]), .busy()
   );
 end
 always_ff @(posedge clk) begin
  if(reset) begin
   state<=IDLE;write_index<=0;read_index<=0;completed_slices<=0;slice_count<=0;protocol_error<=0;
  end else begin
   if(capture_valid && state!=CAPTURE) protocol_error<=1;
   case(state)
    IDLE: if(begin_valid && begin_ready) begin
     slice_count<=slices;completed_slices<=0;state<=WAIT_RESERVE;
    end
    WAIT_RESERVE: if(reserve_valid && reserve_ready) begin write_index<=0;state<=CAPTURE;end
    CAPTURE: if(capture_valid) begin
     buffer_mem[write_index]<=capture_bits;
     if(&write_index) begin read_index<=0;state<=DRAIN;end
     else write_index<=write_index+1;
    end
    DRAIN: if(feed) begin
     if(&read_index) begin
      completed_slices<=completed_slices+1;
      if(completed_slices+1==slice_count) state<=OUTPUTS;
      else state<=WAIT_RESERVE;
     end else read_index<=read_index+1;
    end
    OUTPUTS: if(out_valid && out_ready && (&out_index)) state<=IDLE;
    default: state<=IDLE;
   endcase
  end
 end
endmodule
