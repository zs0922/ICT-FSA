#include "Vscore_capture.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <random>
uint32_t bits(float x){uint32_t y;std::memcpy(&y,&x,4);return y;}
float value(uint32_t x){float y;std::memcpy(&y,&x,4);return y;}
void check(bool c,const char*s){if(!c){std::fprintf(stderr,"FAIL %s\n",s);std::exit(1);}}
int main(){
 Vscore_capture d;std::mt19937 rng(77);unsigned checks=0,adds=0,ticks=0;
 auto eval=[&](){d.clk=0;d.eval();};
 auto tick=[&](){d.clk=1;d.eval();ticks++;d.clk=0;d.eval();};
 auto reset=[&](){d.reset=1;d.begin_valid=0;d.reserve_valid=0;d.capture_valid=0;d.sum_valid=0;d.add_ready=0;d.out_ready=0;tick();d.reset=0;};
 reset();
 for(unsigned trial=0;trial<12;trial++){
  unsigned ns=trial%3==0?1:trial%3==1?4:8;
  d.slices=ns;d.begin_valid=1;eval();check(d.begin_ready,"begin blocked");tick();d.begin_valid=0;
  std::array<int,16> delay;delay.fill(-1);
  std::array<uint32_t,16> response{};
  std::array<uint32_t,256> expected{};
  unsigned launched=0,beat=16,received=0,held=0;
  std::array<uint32_t,16> previous{};
  for(unsigned cycle=0;received<16 && cycle<100000;cycle++){
   d.reserve_valid=launched<ns;
   d.capture_valid=beat<16;
   for(unsigned lane=0;lane<16;lane++)d.capture_bits[lane]=bits(float(int((launched*13+beat*7+lane+trial)%53)-26)*.25f);
   // Long initial all-adder stall proves capture space was actually reserved.
   d.add_ready=cycle<80?0:uint16_t(rng());d.sum_valid=0;d.out_ready=rng()%4!=0;
   for(unsigned lane=0;lane<16;lane++){if(delay[lane]==0)d.sum_valid|=1u<<lane;d.sum_bits[lane]=response[lane];}
   eval();
   if(held){check(d.out_valid,"lost output valid");for(unsigned lane=0;lane<16;lane++)check(d.out_bits[lane]==previous[lane],"output changed while stalled");}
   held=d.out_valid&&!d.out_ready;for(unsigned lane=0;lane<16;lane++)previous[lane]=d.out_bits[lane];
   bool reserve=d.reserve_valid&&d.reserve_ready;
   bool capture=d.capture_valid;
   if(capture){for(unsigned lane=0;lane<16;lane++){unsigned i=beat*16+lane;float x=value(d.capture_bits[lane]);expected[i]=launched==1?bits(x):bits(value(expected[i])+x);}}
   uint16_t ah=d.add_valid&d.add_ready,sh=d.sum_valid&d.sum_ready;
   for(unsigned lane=0;lane<16;lane++)if(ah&(1u<<lane)){check(delay[lane]<0,"duplicate add");response[lane]=bits(value(d.add_a[lane])+value(d.add_b[lane]));delay[lane]=1+int(rng()%15);adds++;}
   if(d.out_valid&&d.out_ready){check(d.out_index==received,"row order");for(unsigned lane=0;lane<16;lane++){check(d.out_bits[lane]==expected[received*16+lane],"wrong bank data");checks++;}received++;}
   check(!d.protocol_error,"legal capture flagged");tick();
   for(unsigned lane=0;lane<16;lane++){if(sh&(1u<<lane))delay[lane]=-1;else if(delay[lane]>0)delay[lane]--;}
   if(capture)beat++;
   if(reserve){check(beat==16,"overlapping captures");beat=0;launched++;}
  }
  check(received==16,"timeout");
 }
 // An unsolicited wavefront must be diagnosed, not silently accepted.
 d.capture_valid=1;eval();tick();check(d.protocol_error,"missing protocol diagnostic");reset();eval();check(!d.protocol_error,"reset did not clear diagnostic");
 std::printf("PASS: %u banked words, %u adds, %u cycles; continuous wavefronts and independent adder stalls\n",checks,adds,ticks);
}
