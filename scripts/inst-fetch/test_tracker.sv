module test_tracker;
  reg clock=0;
  always #5 clock=~clock;
  reg aw_fire=0,w_fire=0,w_last=1;
  reg [63:0] aw_addr=0,w_data=0;
  reg [2:0] aw_size=2;
  reg [7:0] aw_len=0,w_strb=0;
  AXI4WriteTracker #(.ADDR_BITS(64),.SIZE_BITS(3),.LEN_BITS(8),.DATA_BITS(64)) dut(.*);
  task write_word(input [63:0] addr, input [63:0] data, input [7:0] mask);
    @(negedge clock);
    aw_addr=addr;w_data=data;w_strb=mask;aw_fire=1;w_fire=1;
    @(negedge clock);
    aw_fire=0;w_fire=0;
  endtask
  initial begin
    #20;
    // Write upper half before lower half; ignored byte lanes contain poison.
    write_word(64'h1004,64'haabbccdd_ffffffff,8'hf0);
    write_word(64'h1000,64'hdeadbeef_11223344,8'h0f);
    // Masked write at end of dump must not overwrite beyond the dump boundary.
    write_word(64'h100c,64'h88776655_ffffffff,8'h10);
    #20;
    $finish;
  end
endmodule
