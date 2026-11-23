module registered_pv_fma(input wire clk,input wire [31:0] a,b,c,
 output reg [31:0] result,output reg underflow);
 reg [31:0] ar,br,cr;
 wire [31:0] value;
 wire uf;
 always @(posedge clk) begin
  ar<=a;br<=b;cr<=c;result<=value;underflow<=uf;
 end
 PVArithmetic fma(.clock(clk),.reset(1'b0),.io_a(ar),.io_b(br),.io_c(cr),.io_out(value),.underflow(uf));
endmodule
