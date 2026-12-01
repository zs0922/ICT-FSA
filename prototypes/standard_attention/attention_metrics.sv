// Observational SA01 performance counters. No output controls the datapath.
//
// START/STOP are boundary edges, not sampled edges. For an accepted START at
// global tick S and STOP at T, elapsed = T-S-1. Event offsets are tick-S, so the
// first sampled edge is offset 1. Absent event timestamps read as UINT64_MAX.
// A single counter bank freezes on STOP; reads return zero until it is frozen.
// START while running and simultaneous START/STOP are observer faults. The
// integration wrapper should reject these commands, and START only when idle.
// STOP never cancels work: busy/error, outstanding memory, or observed activity
// on either excluded boundary marks the snapshot partial. This deliberately
// includes same-edge requests that have not entered the outstanding trackers.
// Independent outstanding trackers keep running between measurement epochs.
//
// AXI accounting is across all observed IDs. Read gap means outstanding read
// beats and !RVALID. Write-response gap means an accepted WLAST is awaiting B
// and !BVALID; it can include time before AW is accepted. These are observed
// channel conditions, not inferred DRAM latency or mutually exclusive phases.
// perf_stage packs four 3-bit classes, low first: finalize, softmax, PV,
// normalize. Classes: idle, progress, input_wait, feedback_wait, output_stall,
// control, fault. Invalid class 7 records a fault and no class counter.
module attention_metrics #(
  // Production is 64. A narrow test instance exercises identical saturation
  // logic in a bounded simulation; global/event timestamps always stay 64-bit.
  parameter integer COUNTER_WIDTH = 64
) (
  input  wire         clk,
  input  wire         reset,
  input  wire         start,
  input  wire         stop,
  input  wire         core_busy,
  input  wire         core_error,
  input  wire         desc_fire,
  input  wire         done_fire,
  input  wire         cmd_valid,
  input  wire         cmd_ready,
  input  wire         cmd_dot,
  input  wire         ar_valid,
  input  wire         ar_ready,
  input  wire [7:0]   ar_len,
  input  wire         r_valid,
  input  wire         r_ready,
  input  wire         aw_valid,
  input  wire         aw_ready,
  input  wire         w_valid,
  input  wire         w_ready,
  input  wire         w_last,
  input  wire         b_valid,
  input  wire         b_ready,
  input  wire         score_valid,
  input  wire         score_ready,
  input  wire [15:0]  score_keep,
  input  wire         weight_valid,
  input  wire         weight_ready,
  input  wire         value_valid,
  input  wire         value_ready,
  input  wire         numerator_valid,
  input  wire         numerator_ready,
  input  wire         out_valid,
  input  wire         out_ready,
  input  wire [11:0]  perf_stage,
  input  wire [3:0]   perf_arith_active,
  input  wire         perf_mac_issue,
  input  wire [4:0]   perf_mac_lanes,
  input  wire [6:0]   read_index,
  output reg  [63:0]  read_value,
  output reg          running,
  output reg          snapshot_valid,
  output reg          overflow,
  output reg          fault_seen,
  output reg          partial,
  output reg  [31:0]  epoch
);
  localparam [63:0] ABSENT = 64'hffffffffffffffff;
  localparam [63:0] COUNTER_MAX = ABSENT >> (64-COUNTER_WIDTH);
  reg [63:0] values [0:71];
  reg [63:0] increment [0:59];
  reg [63:0] global_tick;
  reg [63:0] read_pending, write_address_pending, write_last_pending;
  reg [63:0] read_pending_next, write_address_next, write_last_next;
  reg [64:0] read_credit, address_credit, last_credit;
  reg tracker_fault, tracker_overflow, tracker_fault_latched;
  reg invalid_stage;
  integer i, u;

  wire ar_fire = ar_valid && ar_ready;
  wire r_fire = r_valid && r_ready;
  wire aw_fire = aw_valid && aw_ready;
  wire w_fire = w_valid && w_ready;
  wire b_fire = b_valid && b_ready;
  wire score_fire = score_valid && score_ready;
  wire weight_fire = weight_valid && weight_ready;
  wire numerator_fire = numerator_valid && numerator_ready;
  wire out_fire = out_valid && out_ready;
  wire dot_fire = cmd_valid && cmd_ready && cmd_dot;
  wire accept_start = start && !stop && !running;
  wire accept_stop = stop && !start && running;
  wire boundary_activity = desc_fire || done_fire || cmd_valid || ar_valid ||
                           r_valid || aw_valid || w_valid || b_valid ||
                           score_valid || weight_valid || value_valid ||
                           numerator_valid || out_valid || perf_mac_issue ||
                           (|perf_arith_active) || (perf_stage != 0);
  wire boundary_partial = core_busy || core_error || boundary_activity ||
                          (read_pending != 0) || (write_address_pending != 0) ||
                          (write_last_pending != 0);
  wire [63:0] relative_tick = global_tick - values[70];

  function automatic [63:0] popcount16(input [15:0] mask);
    integer k;
    begin
      popcount16 = 0;
      for (k=0; k<16; k=k+1) popcount16 = popcount16 + {63'b0, mask[k]};
    end
  endfunction

  // Track memory independently of epochs, including START and STOP edges.
  // Same-edge requests and responses are netted before checking underflow.
  always @* begin
    read_credit = {1'b0, read_pending} +
                  (ar_fire ? ({57'b0, ar_len}+65'd1) : 65'd0);
    address_credit = {1'b0, write_address_pending} + (aw_fire ? 65'd1 : 65'd0);
    last_credit = {1'b0, write_last_pending} + ((w_fire && w_last) ? 65'd1 : 65'd0);
    tracker_fault = 0;
    tracker_overflow = 0;
    if (r_fire) begin
      if (read_credit != 0) read_credit = read_credit - 65'd1;
      else tracker_fault = 1;
    end
    if (b_fire) begin
      if (address_credit != 0) address_credit = address_credit - 65'd1;
      else tracker_fault = 1;
      if (last_credit != 0) last_credit = last_credit - 65'd1;
      else tracker_fault = 1;
    end
    tracker_overflow = read_credit[64] || address_credit[64] || last_credit[64];
    read_pending_next = read_credit[64] ? ABSENT : read_credit[63:0];
    write_address_next = address_credit[64] ? ABSENT : address_credit[63:0];
    write_last_next = last_credit[64] ? ABSENT : last_credit[63:0];
  end

  always @(posedge clk) begin
    if (reset) begin
      global_tick <= 0;
      read_pending <= 0;
      write_address_pending <= 0;
      write_last_pending <= 0;
      tracker_fault_latched <= 0;
    end else begin
      if (global_tick != ABSENT) global_tick <= global_tick + 64'd1;
      read_pending <= read_pending_next;
      write_address_pending <= write_address_next;
      write_last_pending <= write_last_next;
      // A lost tracking history makes subsequent snapshots suspect until reset.
      if (tracker_fault || tracker_overflow) tracker_fault_latched <= 1;
    end
  end

  always @* begin
    for (i=0; i<60; i=i+1) increment[i] = 0;
    increment[0] = 1;
    increment[1] = {63'b0, core_busy};
    increment[2] = {63'b0, !core_busy};
    increment[3] = {63'b0, desc_fire};
    increment[4] = {63'b0, done_fire};
    increment[5] = {63'b0, core_error};
    increment[6] = {63'b0, (cmd_valid && cmd_ready && !cmd_dot)};
    increment[7] = {63'b0, dot_fire};
    increment[8] = {63'b0, ar_fire};
    increment[9] = {63'b0, r_fire};
    increment[10] = {63'b0, (ar_valid && !ar_ready)};
    increment[11] = {63'b0, ((read_pending != 0) && !r_valid)};
    increment[12] = {63'b0, (r_valid && !r_ready)};
    increment[13] = {63'b0, aw_fire};
    increment[14] = {63'b0, w_fire};
    increment[15] = {63'b0, b_fire};
    increment[16] = {63'b0, (aw_valid && !aw_ready)};
    increment[17] = {63'b0, (w_valid && !w_ready)};
    increment[18] = {63'b0, ((write_last_pending != 0) && !b_valid)};
    increment[19] = {63'b0, score_fire};
    increment[20] = {63'b0, weight_fire};
    increment[21] = {63'b0, (value_valid && value_ready)};
    increment[22] = {63'b0, numerator_fire};
    increment[23] = {63'b0, out_fire};
    increment[24] = score_fire ? popcount16(score_keep) : 64'd0;
    increment[25] = perf_mac_issue ? {59'b0, perf_mac_lanes} : 64'd0;
    increment[26] = perf_mac_issue ? 64'd16 : 64'd0;
    increment[27] = {63'b0, perf_mac_issue};
    invalid_stage = 0;
    for (u=0; u<4; u=u+1) begin
      if (perf_stage[3*u +: 3] < 7)
        increment[28+7*u+int'(perf_stage[3*u +: 3])] = 1;
      else invalid_stage = 1;
      increment[56+u] = {63'b0, perf_arith_active[u]};
    end
  end

  always @* begin
    read_value = 0;
    if (snapshot_valid && !running && read_index < 72) read_value = values[read_index];
  end

  integer n;
  always @(posedge clk) begin
    if (reset) begin
      running <= 0;
      snapshot_valid <= 0;
      overflow <= 0;
      fault_seen <= 0;
      partial <= 0;
      epoch <= 0;
      for (n=0; n<60; n=n+1) values[n] <= 0;
      for (n=60; n<72; n=n+1) values[n] <= 0;
    end else if (accept_start) begin
      running <= 1;
      snapshot_valid <= 0;
      overflow <= (epoch == 32'hffffffff) || (global_tick == ABSENT) || tracker_overflow;
      fault_seen <= core_error || tracker_fault || tracker_fault_latched;
      partial <= boundary_partial;
      epoch <= epoch + 32'd1;
      for (n=0; n<60; n=n+1) values[n] <= 0;
      for (n=60; n<70; n=n+1) values[n] <= ABSENT;
      values[70] <= global_tick;
      values[71] <= ABSENT;
    end else if (accept_stop) begin
      running <= 0;
      snapshot_valid <= 1;
      partial <= partial || boundary_partial;
      fault_seen <= fault_seen || core_error || tracker_fault || tracker_fault_latched;
      if (global_tick == ABSENT || tracker_overflow) overflow <= 1;
      values[71] <= global_tick;
    end else if (running) begin
      for (n=0; n<60; n=n+1) begin
        if (increment[n] > COUNTER_MAX-values[n]) begin
          values[n] <= COUNTER_MAX;
          overflow <= 1;
        end else values[n] <= values[n] + increment[n];
      end
      if (core_error || tracker_fault || tracker_fault_latched || invalid_stage ||
          (perf_mac_issue && perf_mac_lanes > 16) || start) fault_seen <= 1;
      // An explicit stage fault is valid for partition accounting, but is still
      // a fault condition rather than useful progress.
      for (n=0; n<4; n=n+1)
        if (perf_stage[3*n +: 3] == 6) fault_seen <= 1;
      if (global_tick == ABSENT || tracker_overflow) overflow <= 1;
      if (desc_fire && values[60] == ABSENT) values[60] <= relative_tick;
      if (done_fire) values[61] <= relative_tick;
      if (score_fire && values[62] == ABSENT) values[62] <= relative_tick;
      if (weight_fire && values[63] == ABSENT) values[63] <= relative_tick;
      if (numerator_fire && values[64] == ABSENT) values[64] <= relative_tick;
      if (out_fire && values[65] == ABSENT) values[65] <= relative_tick;
      if (r_fire) values[66] <= relative_tick;
      if (b_fire) values[67] <= relative_tick;
      if (dot_fire && values[68] == ABSENT) values[68] <= relative_tick;
      if (dot_fire) values[69] <= relative_tick;
    end else if (start && stop) begin
      fault_seen <= 1;
    end
  end

  generate
    if (COUNTER_WIDTH < 1 || COUNTER_WIDTH > 64) begin : invalid_counter_width
      initial $fatal(1, "COUNTER_WIDTH must be in [1,64]");
    end
  endgenerate
endmodule
