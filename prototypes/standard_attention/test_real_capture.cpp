#include "Vreal_score_capture.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <cfenv>
#include <cmath>
uint32_t bits(float x){uint32_t y;std::memcpy(&y,&x,4);return y;}
float value(uint32_t x){float y;std::memcpy(&y,&x,4);return y;}
void check(bool c,const char*s){if(!c){std::fprintf(stderr,"FAIL %s\n",s);std::exit(1);}}
int main(){
 check(std::fegetround()==FE_TONEAREST,"oracle requires binary32 round-to-nearest");
 static_assert(sizeof(float)==4,"oracle requires binary32");
 Vreal_score_capture d;std::mt19937 rng(77);unsigned checks=0,adds=0,ticks=0;
 auto eval=[&](){d.clk=0;d.eval();};
 auto tick=[&](){d.clk=1;d.eval();ticks++;d.clk=0;d.eval();};
 auto reset=[&](){d.reset=1;d.begin_valid=0;d.reserve_valid=0;d.capture_valid=0;d.request_enable=0;d.response_enable=0;d.out_ready=0;tick();d.reset=0;};
 reset();
 // Exercise reset while the real arithmetic response registers contain results.
 d.slices=4;d.begin_valid=1;eval();check(d.begin_ready,"reset fixture begin");tick();d.begin_valid=0;
 for(unsigned sl=0;sl<2;sl++) {
  d.reserve_valid=1;unsigned guard=0;
  do {eval();if(d.reserve_ready)break;tick();check(++guard<1000,"reset fixture reserve timeout");}while(true);
  tick();d.reserve_valid=0;
  for(unsigned beat=0;beat<16;beat++){d.capture_valid=1;for(unsigned l=0;l<16;l++)d.capture_bits[l]=bits(1.0f);tick();}
  d.capture_valid=0;
 }
 d.request_enable=65535;d.response_enable=0;
 unsigned guard=0;do{eval();if(d.accepted_add)break;tick();check(++guard<1000,"missing pending arithmetic");}while(true);
 tick();reset();
 for(unsigned trial=0;trial<25;trial++){
  unsigned ns=trial%3==0?1:trial%3==1?4:8;
  d.slices=ns;d.begin_valid=1;eval();check(d.begin_ready,"begin blocked");tick();d.begin_valid=0;
  std::array<uint32_t,256> expected{};
  unsigned launched=0,beat=16,received=0,held=0;
  std::array<uint32_t,16> previous{};
  for(unsigned cycle=0;received<16 && cycle<100000;cycle++){
   d.reserve_valid=launched<ns;
   d.capture_valid=beat<16;
   // Domain: bounded finite normals, exact cancellation and half-ULP ties.
   // No underflow/overflow or subnormal inputs: host binary32 RNE is a valid
   // independent oracle here, NOT a universal EasyFloat special-value oracle.
   for(unsigned lane=0;lane<16;lane++) {
    uint32_t x = bits(float(int((launched*13+beat*7+lane+trial)%53)-26)*.25f);
    if(trial>=12) x=(rng()&0x807fffffu)|((110u+rng()%31u)<<23);
    if(trial>=12 && lane==0) x=bits(launched%2 ? -1.0f : 1.0f);
    if(trial>=12 && lane==1) x=launched==1 ? 0x3f800000u : 0x33800000u;
    d.capture_bits[lane]=x;
   }
   // Long initial all-adder stall proves capture space was actually reserved.
   d.request_enable=cycle<80?0:uint16_t(rng());d.response_enable=uint16_t(rng());d.out_ready=rng()%4!=0;
   eval();
   if(held){check(d.out_valid,"lost output valid");for(unsigned lane=0;lane<16;lane++)check(d.out_bits[lane]==previous[lane],"output changed while stalled");}
   held=d.out_valid&&!d.out_ready;for(unsigned lane=0;lane<16;lane++)previous[lane]=d.out_bits[lane];
   bool reserve=d.reserve_valid&&d.reserve_ready;
   bool capture=d.capture_valid;
   if(capture){for(unsigned lane=0;lane<16;lane++){unsigned i=beat*16+lane;float x=value(d.capture_bits[lane]);expected[i]=launched==1?bits(x):bits(value(expected[i])+x);}}
   adds += __builtin_popcount(d.accepted_add);
   if(d.out_valid&&d.out_ready){check(d.out_index==received,"row order");for(unsigned lane=0;lane<16;lane++){check(d.out_bits[lane]==expected[received*16+lane],"wrong bank data");checks++;}received++;}
   check(!d.protocol_error,"legal capture flagged");tick();
   if(capture)beat++;
   if(reserve){check(beat==16,"overlapping captures");beat=0;launched++;}
  }
  check(received==16,"timeout");
 }
 // An unsolicited wavefront must be diagnosed, not silently accepted.
 d.capture_valid=1;eval();tick();check(d.protocol_error,"missing protocol diagnostic");reset();eval();check(!d.protocol_error,"reset did not clear diagnostic");
 std::printf("PASS: %u banked words, %u adds, %u cycles; continuous wavefronts and real EasyFloat FMA(a,1,b), independent request/response stalls\n",checks,adds,ticks);
}
