#include "Vscore_finalize.h"
#include <array>
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>

static uint32_t bits(float x) { uint32_t y; std::memcpy(&y,&x,4); return y; }
static float value(uint32_t x) { float y; std::memcpy(&y,&x,4); return y; }
static void check(bool x,const char *why) { if(!x) { std::fprintf(stderr,"FAIL: %s\n",why); std::exit(1); } }
struct Desc { unsigned dim; uint32_t qb,qe,kb,kv; bool causal; };
using Tile = std::array<std::array<uint32_t,16>,16>;
struct Expected { Tile scores{}; std::array<uint16_t,16> keep{}; std::array<uint32_t,16> maxima{}; uint16_t valid=0; };
static uint32_t scale(unsigned d) { return bits(static_cast<float>(1.0/std::sqrt(double(d)))); }
static Expected oracle(const Desc &p,const Tile &x) {
 Expected e;
 for(unsigned beat=0;beat<16;beat++) for(unsigned lane=0;lane<16;lane++) {
  uint64_t q=uint64_t(p.qb)+lane,k=uint64_t(p.kb)+beat;
  bool keep=q<p.qe && k<p.kv && (!p.causal || k<=q);
  if(!keep) continue;
  // Independent host arithmetic, finite bounded normal domain. This is NOT an
  // oracle for EasyFloat's overflow, NaN, signed-zero or denormal behavior.
  uint32_t s=bits(std::fma(value(x[beat][lane]),value(scale(p.dim)),0.0f));
  e.scores[beat][lane]=s; e.keep[beat]|=uint16_t(1u<<lane);
  if(!(e.valid&(1u<<lane)) || value(s)>value(e.maxima[lane])) e.maxima[lane]=s;
  e.valid|=uint16_t(1u<<lane);
 }
 return e;
}
int main() {
 check(std::fegetround()==FE_TONEAREST,"requires host binary32 round-to-nearest");
 static_assert(sizeof(float)==4 && std::numeric_limits<float>::is_iec559,"requires IEEE binary32");
 Vscore_finalize d; std::mt19937 rng(0x51ca1e); unsigned cycles=0,tiles=0,words=0,maxchecks=0,rejects=0;
 auto eval=[&](){d.clk=0;d.eval();};
 auto tick=[&](){d.clk=1;d.eval();cycles++;d.clk=0;d.eval();};
 auto reset=[&](){d.reset=1;d.begin_valid=0;d.in_valid=0;d.out_ready=0;tick();tick();d.reset=0;eval();check(!d.protocol_error,"reset must clear fault");check(!d.out_valid,"reset must flush output");};
 auto desc=[&](const Desc&p){d.head_dim=p.dim;d.query_base=p.qb;d.query_end=p.qe;d.key_base=p.kb;d.kv_length=p.kv;d.causal=p.causal;};
 auto begin=[&](const Desc&p){desc(p);d.begin_valid=1;eval();check(d.begin_ready,"begin must be ready at idle");tick();d.begin_valid=0;};
 auto wait_input=[&](){eval();for(unsigned c=0;c<20&&!d.in_ready&&!d.protocol_error;++c)tick();check(d.in_ready,"input backpressure timeout");};
 auto expect_fault=[&](){eval();check(d.protocol_error,"invalid input not diagnosed");for(unsigned c=0;c<5;c++){d.begin_valid=1;d.in_valid=1;d.out_ready=1;eval();check(!d.begin_ready && !d.in_ready && !d.out_valid,"fault must stop transactions");tick();}rejects++;reset();};
 auto fixture=[&](const Desc&p,unsigned n){
  Tile x{};
  for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++) {
   // All valid scores negative for selected lanes: zero-masking must not win max.
   float f=float(int((b*31+l*13+n*7)%101)-50)*0.125f;
   if(l%3==0)f=-float(1+(b+l+n)%31)*0.25f;
   if(f==0)f=0.375f;
   bool keep=uint64_t(p.qb)+l<p.qe && uint64_t(p.kb)+b<p.kv && (!p.causal || uint64_t(p.kb)+b<=uint64_t(p.qb)+l);
   x[b][l]=bits(keep?f:65536.0f); // Forbidden enormous score must never affect max.
   if(keep && n>=24 && l%3!=0) x[b][l]=(rng()&0x807fffffu)|((110u+rng()%31u)<<23);
   if(keep && b==0 && l==1) x[b][l]=0; // Positive zero is explicitly supported.
   if(keep && n>=1000) {
    unsigned min_allowed=p.dim==16?3:p.dim==64?4:5;
    const std::array<uint32_t,8> edge{{0u,0x80000000u,min_allowed<<23,
      0x80000000u|(min_allowed<<23),0x7f7fffffu,0xff7fffffu,
      (min_allowed<<23)|0x7fffffu,0x80000000u|(min_allowed<<23)|0x7fffffu}};
    x[b][l]=edge[l%8];
   }
  }
  return x;
 };
 auto run=[&](const Desc&p,unsigned n){
  Tile x=fixture(p,n); Expected e=oracle(p,x);begin(p);
  unsigned sent=0,received=0; bool held=false; std::array<uint32_t,16> prev{};uint16_t prevkeep=0;unsigned previndex=0;bool done=false;
  for(unsigned c=0;c<5000 && !done;c++) {
   // Intentionally mutate the live descriptor, including invalid values, after
   // begin. All arithmetic/masking must use the latched descriptor.
   desc(Desc{7,UINT32_MAX,0,UINT32_MAX,0,!p.causal});
   d.in_valid=sent<16 && (rng()%4!=0); d.in_index=sent&15;
   for(unsigned l=0;l<16;l++)d.in_bits[l]=sent<16?x[sent][l]:0;
   d.out_ready=c>60 && rng()%3!=0;
   eval();check(!d.protocol_error,"legal transaction raised fault");
   if(held){check(d.out_valid,"out valid lost during stall");check(d.out_index==previndex && d.out_keep==prevkeep,"out metadata changed during stall");for(unsigned l=0;l<16;l++)check(d.out_bits[l]==prev[l],"out data changed during stall");}
   if(d.out_valid) {
    check(sent==16,"output before complete tile");check(d.out_index==received,"out beat order");check(d.out_keep==e.keep[received],"mask mismatch");check(d.max_valid==e.valid,"max valid mismatch");
    for(unsigned l=0;l<16;l++){check(d.max_bits[l]==e.maxima[l],"masked maximum mismatch");maxchecks++;check(d.out_bits[l]==e.scores[received][l],"scaled score mismatch");}
   }
   held=d.out_valid&&!d.out_ready;previndex=d.out_index;prevkeep=d.out_keep;for(unsigned l=0;l<16;l++)prev[l]=d.out_bits[l];
   bool takein=d.in_valid&&d.in_ready,takeout=d.out_valid&&d.out_ready;
   if(d.tile_done){check(received==16,"early tile done");done=true;}
   tick();if(takein)sent++;if(takeout){received++;words+=16;}
  }
  check(done && sent==16 && received==16,"tile completion timeout");tiles++;
 };
 reset();
 for(unsigned dim:{16u,64u,128u}) {
  const std::array<Desc,8> cases{{
   {dim,0,16,0,16,false}, {dim,0,16,0,16,true},
   {dim,7,12,0,9,true}, {dim,64,65,64,65,true},
   {dim,0,16,16,32,true}, // all keys future -> all rows masked
   {dim,0,0,0,16,false}, // no valid query rows
   {dim,48,65,48,65,true}, {dim,48,64,64,69,false}
  }};
  for(const auto&p:cases)run(p,tiles);
  for(unsigned r=0;r<20;r++) {
   uint32_t qb=rng()%80,kb=rng()%80;
   run({dim,qb,qb+uint32_t(rng()%17),kb,kb+uint32_t(rng()%17),bool(rng()%2)},tiles);
  }
 }
 // Boundary arithmetic uses an independent host fma with gradual underflow.
 // The minimum allowed exponent scales to a normal result (not a subnormal).
 for(unsigned dim:{16u,64u,128u}) {
  run({dim,0,16,0,16,false},1000+dim);
  // Highest non-wrapping block base. End is exclusive: final lane/key invalid.
  run({dim,UINT32_MAX-15,UINT32_MAX,UINT32_MAX-15,UINT32_MAX,true},tiles);
 }
 // Descriptor validation is an explicit fail-stop diagnostic, not a fallback.
 for(const auto&p:std::array<Desc,5>{{{32,0,16,0,16,false},{16,8,7,0,16,false},{16,UINT32_MAX-14,UINT32_MAX,0,16,false},{16,0,16,UINT32_MAX-14,UINT32_MAX,false},{0,0,16,0,16,false}}}){begin(p);expect_fault();}
 for(uint32_t bad:{0x7f800000u,0xff800000u,0x7fc00001u,0x00000001u,0x00800000u}) {
  begin({64,0,0,0,0,true});d.in_valid=1;d.in_index=0;
  for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(1.0f);
  d.in_bits[7]=bad;eval();check(d.in_ready,"input not ready for bad-value fixture");tick();expect_fault();
 }
 for(unsigned dim:{16u,64u,128u}) {
  unsigned min_rejected=dim==16?2:dim==64?3:4;
  begin({dim,0,16,0,16,false});d.in_valid=1;d.in_index=0;
  for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(1.0f);
  d.in_bits[3]=min_rejected<<23;tick();expect_fault();
 }
 // A bad final beat must not release a partial tile or valid maxima to consumer.
 begin({128,0,16,0,16,false});d.in_valid=1;d.out_ready=1;
 for(unsigned b=0;b<16;b++) {
  wait_input();d.in_index=b;for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(1.0f);
  if(b==15)d.in_bits[15]=0x7f800000u;
  eval();check(!d.out_valid,"partial invalid tile leaked before final validation");tick();
 }
 expect_fault();
 begin({16,0,16,0,16,false});d.in_valid=1;d.in_index=2;for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(1.0f);tick();expect_fault();
 // Mid-capture reset and reset with a stalled output must discard old metadata,
 // score payload and maxima, allowing a new complete transaction without leaks.
 begin({128,0,16,0,16,true});d.in_valid=1;for(unsigned b=0;b<7;b++){wait_input();d.in_index=b;for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(2.0f);tick();}reset();run({64,64,65,64,65,true},tiles);
 begin({16,0,16,0,16,false});d.in_valid=1;for(unsigned b=0;b<16;b++){wait_input();d.in_index=b;for(unsigned l=0;l<16;l++)d.in_bits[l]=bits(2.0f);tick();}d.in_valid=0;d.out_ready=0;for(unsigned c=0;c<100&&!d.out_valid;c++)tick();check(d.out_valid,"reset fixture no output");reset();run({128,0,16,16,32,true},tiles);
 // Reset after accepted output beats, while the next memory beat is loading.
 for(unsigned cut: {0u,7u,14u}) {
  begin({16,0,16,0,16,false});d.in_valid=1;
  for(unsigned b=0;b<16;++b){wait_input();d.in_index=b;for(unsigned l=0;l<16;++l)d.in_bits[l]=bits(2.f);tick();}
  d.in_valid=0;d.out_ready=1;
  for(unsigned b=0;b<=cut;++b){
   for(unsigned c=0;c<100&&!d.out_valid;++c)tick();
   check(d.out_valid&&d.out_index==b,"prefetch reset fixture missing output beat");tick();
  }
  eval();check(!d.out_valid,"prefetch interval must hide unregistered payload");
  reset();for(unsigned c=0;c<10;++c){tick();check(!d.out_valid&&!d.tile_done,"prefetch reset leaked output");}
  run({64,64,65,64,65,true},tiles);
 }
 std::printf("PASS: 3 output-prefetch reset/restarts\n");
 // Sweep capture/FMA/result/commit boundaries in all sixteen input beats.
 for(unsigned age=0;age<80;++age){
  begin({128,0,16,0,16,true});unsigned sent=0;
  for(unsigned c=0;c<age;++c){
   d.in_valid=sent<16;d.in_index=sent&15;for(unsigned l=0;l<16;++l)d.in_bits[l]=bits(2.f);
   eval();bool take=d.in_valid&&d.in_ready;tick();if(take)++sent;
  }
  reset();for(unsigned c=0;c<10;++c){tick();check(!d.out_valid&&!d.tile_done&&!d.protocol_error,"stale score after reset");}
  run({64,64,65,64,65,true},tiles);
 }
 std::printf("PASS: 80 score arithmetic-boundary reset/restarts\n");
 std::printf("PASS: %u tiles, %u scaled words, %u max checks, %u rejected transactions, %u cycles; real EasyFloat scale + absolute causal/padding mask + masked max; no softmax/PV\n",tiles,words,maxchecks,rejects,cycles);
}
