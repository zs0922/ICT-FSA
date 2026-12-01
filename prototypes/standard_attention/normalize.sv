// Prototype: serial real reciprocal preparation, 16-lane normalization.
// No frequency/area claim. Sticky fail-closed error; reset required to recover.
module normalize(
 input logic clk,reset,
 input logic begin_valid, output logic begin_ready,
 input logic [7:0] value_dim,
 input logic [511:0] denominator,input logic [15:0] row_valid,
 input logic in_valid,output logic in_ready,
 input logic [511:0] numerator,input logic [6:0] in_index,
 output logic out_valid,input logic out_ready,
 output logic [511:0] out_bits,output logic [6:0] out_index,
 output logic done,protocol_error,busy,
 output logic [2:0] perf_class, output logic perf_arith_active
);
 localparam IDLE=0,RECIP=1,STREAM=2,FAULT=3,PRODUCT=4,PUBLISH=5;
 logic [2:0] state;
 logic [1:0] product_age;
 logic [511:0] product_input;
 logic [6:0] product_index;
`ifdef FSA_NORMALIZE_PRODUCT_PIPELINE
 logic [511:0] held_products;
 logic [15:0] held_product_fault;
 wire [511:0] mul_input=product_input;
`else
 wire [511:0] mul_input=numerator;
`endif
 logic [511:0] den; logic [15:0] rows;
 logic received_all;logic [7:0] dim;logic [6:0] expected_index;
 logic [3:0] lane;
 logic [31:0] factors[16];wire [31:0] products[16];
 wire reciprocal_valid;wire [31:0] reciprocal;
 wire [31:0] selected_den=den[32*lane+:32];
 wire reciprocal_enable=state==RECIP && rows[lane];
 logic begin_bad,input_bad,product_bad;
 logic [15:0] product_fault;
 function automatic logic bad_float(input logic [31:0] x);
   bad_float=(x[30:23]==255)||((x[30:23]==0)&&(x[22:0]!=0));
 endfunction
 always_comb begin
  begin_bad=!(value_dim==16||value_dim==64||value_dim==128);
  input_bad=in_index!=expected_index;product_fault=0;
  for(integer i=0;i<16;i=i+1) begin
   if(row_valid[i]) begin
    if(denominator[32*i+31] || denominator[32*i+:31]<31'h3f800000 || bad_float(denominator[32*i+:32])) begin_bad=1;
   end else if(denominator[32*i+:32]!=0) begin_bad=1;
   if(bad_float(numerator[32*i+:32])) input_bad=1;
   if(rows[i] && bad_float(products[i])) product_fault[i]=1;
   // EasyFloat flushes subnormal results: reject nonzero underflow conservatively.
   if(rows[i] && mul_input[32*i+:31]!=0 && products[i][30:23]==0) product_fault[i]=1;
  end
  product_bad=|product_fault;
 end
 assign begin_ready=state==IDLE;
 assign in_ready=state==STREAM && !received_all && (!out_valid||out_ready);
 assign busy=state!=IDLE;
 NormalizeArithmetic arithmetic(.clock(clk),.reset(reset),
 .io_denominator(selected_den),.io_reciprocal_enable(reciprocal_enable),
 .io_reciprocal_valid(reciprocal_valid),.io_reciprocal(reciprocal),
 .io_numerator_0(mul_input[0+:32]),.io_factors_0(factors[0]),.io_result_0(products[0]),
 .io_numerator_1(mul_input[32+:32]),.io_factors_1(factors[1]),.io_result_1(products[1]),
 .io_numerator_2(mul_input[64+:32]),.io_factors_2(factors[2]),.io_result_2(products[2]),
 .io_numerator_3(mul_input[96+:32]),.io_factors_3(factors[3]),.io_result_3(products[3]),
 .io_numerator_4(mul_input[128+:32]),.io_factors_4(factors[4]),.io_result_4(products[4]),
 .io_numerator_5(mul_input[160+:32]),.io_factors_5(factors[5]),.io_result_5(products[5]),
 .io_numerator_6(mul_input[192+:32]),.io_factors_6(factors[6]),.io_result_6(products[6]),
 .io_numerator_7(mul_input[224+:32]),.io_factors_7(factors[7]),.io_result_7(products[7]),
 .io_numerator_8(mul_input[256+:32]),.io_factors_8(factors[8]),.io_result_8(products[8]),
 .io_numerator_9(mul_input[288+:32]),.io_factors_9(factors[9]),.io_result_9(products[9]),
 .io_numerator_10(mul_input[320+:32]),.io_factors_10(factors[10]),.io_result_10(products[10]),
 .io_numerator_11(mul_input[352+:32]),.io_factors_11(factors[11]),.io_result_11(products[11]),
 .io_numerator_12(mul_input[384+:32]),.io_factors_12(factors[12]),.io_result_12(products[12]),
 .io_numerator_13(mul_input[416+:32]),.io_factors_13(factors[13]),.io_result_13(products[13]),
 .io_numerator_14(mul_input[448+:32]),.io_factors_14(factors[14]),.io_result_14(products[14]),
 .io_numerator_15(mul_input[480+:32]),.io_factors_15(factors[15]),.io_result_15(products[15]));
 // Output backpressure takes priority in STREAM, where an older result
 // can coexist with a missing next input. Reset/fault have higher priority.
 always_comb begin
  perf_class=3'd0; perf_arith_active=1'b0;
  if(!reset) begin
   case(state)
    IDLE: perf_class=begin_valid && begin_ready ? 3'd1 : 3'd0;
    RECIP: begin
     perf_arith_active=rows[lane];
     perf_class=!rows[lane] ? 3'd5 : (reciprocal_valid ? 3'd1 : 3'd3);
    end
    STREAM: begin
     if(out_valid && !out_ready) perf_class=3'd4;
     else if((in_valid && in_ready) || (out_valid && out_ready)) perf_class=3'd1;
     else if(!received_all && !in_valid) perf_class=3'd2;
     else perf_class=3'd5;
`ifndef FSA_NORMALIZE_PRODUCT_PIPELINE
     perf_arith_active=in_valid && in_ready;
`endif
    end
    PRODUCT: begin
     perf_arith_active=1'b1;
     perf_class=product_age<2 ? 3'd3 : 3'd1;
    end
    PUBLISH: perf_class=3'd5;
    default: perf_class=3'd6;
   endcase
  end
 end
 always_ff @(posedge clk) begin
  if(reset) begin
   state<=IDLE;product_age<=0;product_input<=0;product_index<=0;protocol_error<=0;done<=0;out_valid<=0;out_bits<=0;out_index<=0;
   received_all<=0;den<=0;rows<=0;dim<=0;expected_index<=0;lane<=0;
   for(integer i=0;i<16;i=i+1) factors[i]<=0;
  end else begin
   done<=0;
   if(out_valid && out_ready) begin
    out_valid<=0;
    if({1'b0,out_index}+8'd1==dim) begin state<=IDLE;done<=1;end
   end
   case(state)
    IDLE: if(begin_valid) begin
     if(begin_bad) begin state<=FAULT;protocol_error<=1;end
     else begin received_all<=0;den<=denominator;rows<=row_valid;dim<=value_dim;expected_index<=0;lane<=0;state<=RECIP;end
    end
    RECIP: if(!rows[lane] || reciprocal_valid) begin
     if(rows[lane] && (bad_float(reciprocal)||reciprocal[31]||reciprocal[30:23]==0)) begin state<=FAULT;protocol_error<=1;end
     else begin
      factors[lane]<=rows[lane]?reciprocal:32'd0;
      if(lane==15) state<=STREAM;else lane<=lane+1'b1;
     end
    end
`ifdef FSA_NORMALIZE_PRODUCT_PIPELINE
    STREAM: if(in_valid && in_ready) begin
     if(input_bad) begin state<=FAULT;protocol_error<=1;out_valid<=0;end
     else begin product_input<=numerator;product_index<=in_index;product_age<=0;state<=PRODUCT;end
    end
    PRODUCT: begin
     // Registered operands -> two FMA stages -> local capture -> publish.
     if(product_age<2) product_age<=product_age+1'b1;
     else begin
      // No global validity reduction controls the arithmetic-result registers.
      for(integer i=0;i<16;i=i+1) held_products[32*i+:32]<=rows[i]?products[i]:32'd0;
      held_product_fault<=product_fault;state<=PUBLISH;
     end
    end
    PUBLISH: begin
     if(|held_product_fault) begin state<=FAULT;protocol_error<=1;out_valid<=0;end
     else begin
      out_valid<=1;out_index<=product_index;state<=STREAM;
      out_bits<=held_products;
      expected_index<=expected_index+1'b1;
      if({1'b0,product_index}+8'd1==dim) received_all<=1;
     end
    end
`else
    STREAM: if(in_valid && in_ready) begin
     if(input_bad||product_bad) begin state<=FAULT;protocol_error<=1;out_valid<=0;end
     else begin
      out_valid<=1;out_index<=in_index;
      for(integer i=0;i<16;i=i+1) out_bits[32*i+:32]<=rows[i]?products[i]:32'd0;
      expected_index<=expected_index+1'b1;
      if({1'b0,in_index}+8'd1==dim) received_all<=1;
     end
    end
`endif
    FAULT: out_valid<=0;
   endcase
  end
 end
endmodule
