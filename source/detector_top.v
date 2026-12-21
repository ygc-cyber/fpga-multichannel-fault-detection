// Complete four-node site detector including residual accumulation,
// order-independent four-node aggregation and threshold comparison.
module detector_top #(
 parameter CHANNELS=16, parameter DATA_W=16, parameter SERIAL=0,
 parameter ELASTIC=1, parameter THRESHOLD=94568,
 parameter CH_W=$clog2(CHANNELS),parameter ACC_W=DATA_W+8,
 parameter TOTAL_W=DATA_W+10,parameter SITES=CHANNELS/4
)(
 input wire clk,input wire rst,
 input wire in_valid,output wire in_ready,
 input wire [CH_W-1:0] in_channel,
 input wire [DATA_W-1:0] in_sample,in_lower,in_upper,
 input wire in_first,in_last,
 output reg out_valid,input wire out_ready,
 output reg [CH_W-1:0] out_channel,
 output reg [TOTAL_W-1:0] out_score,
 output reg out_fault
);
 wire cv,cr;
 wire [CH_W-1:0] cc;
 wire [ACC_W-1:0] cs;
 generate
 if(SERIAL==0)begin
  envelope_core #(.CHANNELS(CHANNELS),.DATA_W(DATA_W),.ELASTIC(ELASTIC)) core(
   clk,rst,in_valid,in_ready,in_channel,in_sample,in_lower,in_upper,in_first,in_last,cv,cr,cc,cs);
 end else begin
  serial_core #(.CHANNELS(CHANNELS),.DATA_W(DATA_W)) core(
   clk,rst,in_valid,in_ready,in_channel,in_sample,in_lower,in_upper,in_first,in_last,cv,cr,cc,cs);
 end
 endgenerate
 reg [TOTAL_W-1:0] site_sum[0:SITES-1];
 reg [3:0] node_mask[0:SITES-1];
 wire [CH_W-1:0] site=cc>>2;
 wire [3:0] next_mask=node_mask[site] | (4'b0001<<cc[1:0]);
 wire [TOTAL_W-1:0] total=site_sum[site]+cs;
 assign cr=ELASTIC ? (~out_valid|out_ready) : 1'b1;
 integer i;
 always @(posedge clk) begin
  if(rst)begin
   out_valid<=0;out_channel<=0;out_score<=0;out_fault<=0;
   for(i=0;i<SITES;i=i+1)begin site_sum[i]<=0;node_mask[i]<=0;end
  end else if(cr)begin
   out_valid<=0;
   if(cv)begin
    if(next_mask==4'b1111)begin
     out_valid<=1;out_channel<=site;out_score<=total;out_fault<=(total>THRESHOLD);
     site_sum[site]<=0;node_mask[site]<=0;
    end else begin
     site_sum[site]<=total;node_mask[site]<=next_mask;
    end
   end
  end
 end
endmodule
