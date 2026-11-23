// Experimental 256-entry FP32-bit-pattern tile, NOT integrated into FSA.
// Ordered input: 256 scores per dimension slice. First slice initializes;
// later slices use an external FP32 adder. One outstanding add at a time.
// Reset must also flush the external adder; stale responses are not tagged.
module score_tile #(parameter integer INDEX_BITS = 8) (
 input logic clk, reset,
 input logic begin_valid,
 output logic begin_ready,
 input logic [3:0] slices, // only 1, 4, 8 (d16,64,128)
 input logic in_valid,
 output logic in_ready,
 input logic [31:0] in_bits,
 output logic add_valid,
 input logic add_ready,
 output logic [31:0] add_a, add_b,
 input logic sum_valid,
 output logic sum_ready,
 input logic [31:0] sum_bits,
 output logic out_valid,
 input logic out_ready,
 output logic [31:0] out_bits,
 output logic [INDEX_BITS-1:0] out_index,
 output logic busy
);
 typedef enum logic [2:0] {IDLE, INPUTS, REQUEST, RESPONSE, OUTPUTS} state_t;
 state_t state;
 logic [31:0] memory [0:(1<<INDEX_BITS)-1];
 logic [INDEX_BITS-1:0] index;
 logic [3:0] slice_index, slice_count;
 logic [31:0] pending;
 wire supported = slices == 1 || slices == 4 || slices == 8;
 assign begin_ready = state == IDLE && supported && !reset;
 assign busy = state != IDLE;
 assign in_ready = state == INPUTS && !reset;
 assign add_valid = state == REQUEST && !reset;
 assign add_a = memory[index];
 assign add_b = pending;
 assign sum_ready = state == RESPONSE && !reset;
 assign out_valid = state == OUTPUTS && !reset;
 assign out_bits = memory[index];
 assign out_index = index;
 always_ff @(posedge clk) begin
  if(reset) begin
   state <= IDLE; index <= 0; slice_index <= 0; slice_count <= 0; pending <= 0;
  end else begin
   case(state)
    IDLE: if(begin_valid && begin_ready) begin
     state <= INPUTS; index <= 0; slice_index <= 0; slice_count <= slices;
    end
    INPUTS: if(in_valid && in_ready) begin
     if(slice_index == 0) begin
      memory[index] <= in_bits;
      if((&index)) begin
       index <= 0;
       if(slice_count == 1) state <= OUTPUTS;
       else slice_index <= 1;
      end else index <= index + 1;
     end else begin
      pending <= in_bits;
      state <= REQUEST;
     end
    end
    REQUEST: if(add_valid && add_ready) state <= RESPONSE;
    RESPONSE: if(sum_valid && sum_ready) begin
     memory[index] <= sum_bits;
     if((&index)) begin
      index <= 0;
      if(slice_index + 1 == slice_count) state <= OUTPUTS;
      else begin slice_index <= slice_index + 1; state <= INPUTS; end
     end else begin index <= index + 1; state <= INPUTS; end
    end
    OUTPUTS: if(out_valid && out_ready) begin
     if((&index)) begin state <= IDLE; index <= 0; end
     else index <= index + 1;
    end
    default: state <= IDLE;
   endcase
  end
 end
endmodule
