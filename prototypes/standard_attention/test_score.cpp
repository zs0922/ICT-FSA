#include "Vscore_tile.h"
#include <array>
#include <cstdint>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <random>
static uint32_t bits(float x){uint32_t y; std::memcpy(&y,&x,4);return y;}
static float value(uint32_t x){float y;std::memcpy(&y,&x,4);return y;}
static void require(bool x,const char* s){if(!x){std::fprintf(stderr,"FAIL %s\n",s);std::exit(1);}}
int main(){
 Vscore_tile d; std::mt19937 rng(42); unsigned ticks=0, checked=0, adds=0;
 auto eval=[&](){d.clk=0;d.eval();};
 auto tick=[&](){d.clk=1;d.eval();ticks++;d.clk=0;d.eval();};
 auto reset=[&](){d.begin_valid=0;d.in_valid=0;d.add_ready=0;d.sum_valid=0;d.out_ready=0;d.reset=1;tick();d.reset=0;eval();};
 reset();
 for(int trial=0;trial<18;trial++){
  const unsigned ns=trial%3==0?1:(trial%3==1?4:8);
  d.slices=3;eval();require(!d.begin_ready,"unsupported slice count accepted");
  d.slices=ns;d.begin_valid=1;eval();require(d.begin_ready,"not ready after previous tile");tick();d.begin_valid=0;
  std::array<uint32_t,256> expected{};
  unsigned sent=0,received=0;int delay=-1;uint32_t answer=0;
  bool held_out=false,held_add=false;uint32_t old_out=0,old_a=0,old_b=0;unsigned old_index=0;
  for(unsigned cycle=0;received<256 && cycle<100000;cycle++){
   d.in_valid=sent<ns*256 && rng()%3!=0;
   // Deterministic cancellation and small exact fractions across dimension slices.
   float x=float(int((sent*13+trial)%41)-20)*0.125f;
   d.in_bits=bits(x);d.add_ready=rng()%4!=0;d.out_ready=rng()%3!=0;
   d.sum_valid=delay==0;d.sum_bits=answer;eval();
   if(held_out)require(d.out_valid && d.out_bits==old_out && d.out_index==old_index,"output changed under backpressure");
   if(held_add)require(d.add_valid && d.add_a==old_a && d.add_b==old_b,"adder operands changed under backpressure");
   held_out=d.out_valid&&!d.out_ready;old_out=d.out_bits;old_index=d.out_index;
   held_add=d.add_valid&&!d.add_ready;old_a=d.add_a;old_b=d.add_b;
   bool ih=d.in_valid&&d.in_ready, ah=d.add_valid&&d.add_ready, sh=d.sum_valid&&d.sum_ready;
   if(ih){unsigned i=sent%256;expected[i]=sent<256?bits(x):bits(value(expected[i])+x);sent++;}
   if(ah){require(delay<0,"multiple outstanding adds");answer=bits(value(d.add_a)+value(d.add_b));delay=1+int(rng()%8);adds++;}
   if(d.out_valid){require(sent==ns*256,"final output before all slices");}
   if(d.out_valid&&d.out_ready){require(d.out_index==received,"wrong output order");require(d.out_bits==expected[received],"wrong FP32 payload");received++;checked++;}
   tick();
   if(sh)delay=-1;else if(delay>0)delay--;
  }
  require(received==256,"timeout");require(!d.busy,"tile did not retire");
 }
 // Abort a partially initialized tile. Shared reset flushes the adder too.
 d.slices=4;d.begin_valid=1;eval();tick();d.begin_valid=0;d.in_valid=1;d.in_bits=0xffffffff;tick();reset();
 d.slices=1;d.begin_valid=1;eval();require(d.begin_ready,"reset did not reopen");tick();d.begin_valid=0;
 for(unsigned i=0;i<256;i++){d.in_valid=1;d.in_bits=bits(float(i));eval();require(d.in_ready,"reset tile not accepting");tick();}
 d.in_valid=0;d.out_ready=1;
 for(unsigned i=0;i<256;i++){eval();require(d.out_valid && d.out_bits==bits(float(i)),"stale reset data");checked++;tick();}
 std::printf("PASS: %u FP32 words, %u external adds, %u cycles\n",checked,adds,ticks);
}
