module registered_normalize_control(input wire  clk,input wire  reset,input wire  begin_valid,output reg  begin_ready,input wire [7:0] value_dim,input wire [511:0] denominator,input wire [15:0] row_valid,input wire  in_valid,output reg  in_ready,input wire [511:0] numerator,input wire [6:0] in_index,output reg  out_valid,input wire  out_ready,output reg [511:0] out_bits,output reg [6:0] out_index,output reg  done,output reg  protocol_error,output reg  busy);
reg  reset_r;
reg  begin_valid_r;
wire  begin_ready_w;
reg [7:0] value_dim_r;
reg [511:0] denominator_r;
reg [15:0] row_valid_r;
reg  in_valid_r;
wire  in_ready_w;
reg [511:0] numerator_r;
reg [6:0] in_index_r;
wire  out_valid_w;
reg  out_ready_r;
wire [511:0] out_bits_w;
wire [6:0] out_index_w;
wire  done_w;
wire  protocol_error_w;
wire  busy_w;
normalize dut(.clk(clk),.reset(reset_r),.begin_valid(begin_valid_r),.begin_ready(begin_ready_w),.value_dim(value_dim_r),.denominator(denominator_r),.row_valid(row_valid_r),.in_valid(in_valid_r),.in_ready(in_ready_w),.numerator(numerator_r),.in_index(in_index_r),.out_valid(out_valid_w),.out_ready(out_ready_r),.out_bits(out_bits_w),.out_index(out_index_w),.done(done_w),.protocol_error(protocol_error_w),.busy(busy_w));
always @(posedge clk) begin
reset_r<=reset;
begin_valid_r<=begin_valid;
begin_ready<=begin_ready_w;
value_dim_r<=value_dim;
denominator_r<=denominator;
row_valid_r<=row_valid;
in_valid_r<=in_valid;
in_ready<=in_ready_w;
numerator_r<=numerator;
in_index_r<=in_index;
out_valid<=out_valid_w;
out_ready_r<=out_ready;
out_bits<=out_bits_w;
out_index<=out_index_w;
done<=done_w;
protocol_error<=protocol_error_w;
busy<=busy_w;
end
endmodule
