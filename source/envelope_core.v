// Channel-tagged elastic envelope-residual accumulator.
// References are supplied by the synchronous template replay interface.
module envelope_core #(
 parameter CHANNELS=16, parameter DATA_W=16, parameter ELASTIC=1,
 parameter CH_W=$clog2(CHANNELS), parameter ACC_W=DATA_W+8
)(
 input wire clk, input wire rst,
 input wire in_valid, output wire in_ready,
 input wire [CH_W-1:0] in_channel,
 input wire [DATA_W-1:0] in_sample, in_lower, in_upper,
 input wire in_first, in_last,
 output reg out_valid, input wire out_ready,
 output reg [CH_W-1:0] out_channel,
 output reg [ACC_W-1:0] out_score
);
 reg stage_valid, stage_first, stage_last;
 reg [CH_W-1:0] stage_channel;
 reg [DATA_W-1:0] stage_residual;
 reg [ACC_W-1:0] accumulator [0:CHANNELS-1];
 wire advance = ELASTIC ? (~out_valid | out_ready) : 1'b1;
 assign in_ready=advance;
 wire [DATA_W-1:0] excess = in_sample<in_lower ? in_lower-in_sample :
                            in_sample>in_upper ? in_sample-in_upper : {DATA_W{1'b0}};
 wire [ACC_W-1:0] total = (stage_first ? {ACC_W{1'b0}} : accumulator[stage_channel]) + stage_residual;
 integer i;
 always @(posedge clk) begin
   if(rst) begin
     stage_valid<=0; out_valid<=0; out_channel<=0; out_score<=0;
     stage_channel<=0;stage_residual<=0;stage_first<=0;stage_last<=0;
     for(i=0;i<CHANNELS;i=i+1) accumulator[i]<=0;
   end else if(advance) begin
     out_valid<=0;
     if(stage_valid) begin
       accumulator[stage_channel]<=total;
       if(stage_last) begin
         out_valid<=1;out_channel<=stage_channel;out_score<=total;
       end
     end
     stage_valid<=in_valid;
     if(in_valid) begin
       stage_residual<=excess;stage_channel<=in_channel;
       stage_first<=in_first;stage_last<=in_last;
     end
   end
 end
endmodule

// Four-cycle shared engine with the same arithmetic, tags and handshake contract.
module serial_core #(
 parameter CHANNELS=16, parameter DATA_W=16,
 parameter CH_W=$clog2(CHANNELS), parameter ACC_W=DATA_W+8
)(
 input wire clk, input wire rst,
 input wire in_valid, output wire in_ready,
 input wire [CH_W-1:0] in_channel,
 input wire [DATA_W-1:0] in_sample, in_lower, in_upper,
 input wire in_first, in_last,
 output reg out_valid, input wire out_ready,
 output reg [CH_W-1:0] out_channel,
 output reg [ACC_W-1:0] out_score
);
 reg [1:0] state;
 reg [CH_W-1:0] channel;
 reg [DATA_W-1:0] sample_reg,lower_reg,upper_reg,residual;
 reg first_reg,last_reg;
 reg [ACC_W-1:0] accumulator[0:CHANNELS-1];
 wire [ACC_W-1:0] total=(first_reg ? {ACC_W{1'b0}}:accumulator[channel])+residual;
 assign in_ready=(state==0)&&(!out_valid||out_ready);
 integer i;
 always @(posedge clk) begin
   if(rst) begin
     state<=0;out_valid<=0;out_channel<=0;out_score<=0;
     channel<=0;sample_reg<=0;lower_reg<=0;upper_reg<=0;residual<=0;first_reg<=0;last_reg<=0;
     for(i=0;i<CHANNELS;i=i+1)accumulator[i]<=0;
   end else begin
     if(out_valid&&out_ready)out_valid<=0;
     case(state)
       0: if(in_valid&&in_ready) begin
          channel<=in_channel;sample_reg<=in_sample;lower_reg<=in_lower;upper_reg<=in_upper;
          first_reg<=in_first;last_reg<=in_last;state<=1;
       end
       1: begin
          residual<=sample_reg<lower_reg ? lower_reg-sample_reg : sample_reg>upper_reg ? sample_reg-upper_reg : {DATA_W{1'b0}};
          state<=2;
       end
       2: begin
          accumulator[channel]<=total;
          if(last_reg)begin out_valid<=1;out_channel<=channel;out_score<=total;end
          state<=3;
       end
       3: state<=0;
     endcase
   end
 end
endmodule
