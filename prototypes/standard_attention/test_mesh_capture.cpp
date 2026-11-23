#include "Vmesh_score_capture.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <cfenv>
#include <random>

// Independent oracle: FP16 inputs -> reverse-row FP32 FMA per physical slice,
// then ordered FP32 additions across slices. This is NOT a single fused d-dot.
constexpr unsigned N=16;
uint32_t bits(float x){uint32_t u;std::memcpy(&u,&x,4);return u;}
uint16_t half(float x){if(x==0)return 0;uint32_t u=bits(x);return ((u>>16)&0x8000)|((((u>>23)&255)-112)<<10)|((u>>13)&1023);}
float from_half(uint16_t x){if(!(x&0x7fff))return 0;uint32_t u=(uint32_t(x&0x8000)<<16)|((uint32_t((x>>10)&31)+112)<<23)|(uint32_t(x&1023)<<13);float y;std::memcpy(&y,&u,4);return y;}
struct Slice {float q[N][N], k[N][N];uint32_t partial[N][N];};
struct Tile {std::array<Slice,8> slices;unsigned count;float sums[N][N]{};};
Tile make_tile(unsigned count,unsigned seed){
 Tile t{};t.count=count;
 for(unsigned s=0;s<count;s++){
  Slice& a=t.slices[s];
  for(unsigned c=0;c<N;c++)for(unsigned r=0;r<N;r++){
   a.q[c][r]=float(int((c*3+r*5+s*7+seed)%17)-8)*.125f;
   a.k[c][r]=float(int((c*7+r*2+s*3+seed*5)%19)-9)*.25f;
   // Sparse query/key zero pair exercises FP32 low bits, then cross-slice
   // cancellation. Inputs remain exactly representable binary16 normals/zero.
   if(c==0){a.q[c][r]=r==0?1.0009765625f:0;
            a.k[c][r]=r==0?(s%2?-1.0009765625f:1.0009765625f):0;}
   // Different powers of two keep rounding/order meaningful without overflow.
   if(c==1){a.q[c][r]=r==0?1.0f:0;
            a.k[c][r]=r==0?(s==0?16.0f:s==1?-16.0f:0.00006103515625f):0;}
   if(c==2){a.q[c][r]=r==0?(s==0?1.0009765625f:1.0f):0;
            a.k[c][r]=r==0?(s==0?1.0009765625f:s==1?-1.0f:0):0;}
   // Ordered partials 2^24, 1, -2^24 distinguish sequential binary32
   // accumulation (0) from reassociation/full-d dot (1).
   if(c==3){a.q[c][r]=r==0?((s==0||s==2)?4096.0f:1.0f):0;
            a.k[c][r]=r==0?(s==0?4096.0f:s==1?1.0f:s==2?-4096.0f:0):0;}
   a.q[c][r]=from_half(half(a.q[c][r]));a.k[c][r]=from_half(half(a.k[c][r]));
  }
  for(unsigned c=0;c<N;c++)for(unsigned j=0;j<N;j++){
   float v=0;for(int r=N-1;r>=0;r--)v=std::fma(a.q[c][r],a.k[j][r],v);
   a.partial[c][j]=bits(v);t.sums[c][j]=s==0?v:std::fma(t.sums[c][j],1.0f,v);
  }
 }
 return t;
}
struct Bench {
 Vmesh_score_capture d;std::mt19937 rng{741};unsigned cycle=0;
 unsigned rawChecks=0,alignedChecks=0,outputChecks=0,precisionChecks=0,adds=0;
 unsigned tileAdds=0,received=0,launched=0,outputStalls=0,responseBlocked=0;
 unsigned tileRawStart=0,tileAlignedStart=0;
 unsigned responseBlockUntil=0,firstHold=0,lastHold=0;
 bool forceResponseBlock=false,held=false,active=false;
 std::array<uint32_t,N> heldBits{};unsigned heldIndex=0;
 Tile* tile=nullptr;Slice* slice=nullptr;unsigned kbase=0;
 void fail(const char* what,unsigned lane=0,unsigned beat=0,uint32_t got=0,uint32_t expected=0){
  std::fprintf(stderr,"FAIL %s cycle=%u lane=%u beat=%u got=%08x expected=%08x\n",what,cycle,lane,beat,got,expected);std::exit(1);
 }
 void check(bool ok,const char* s){if(!ok)fail(s);}
 void idle(){d.pe_valid=0;for(unsigned r=0;r<N;r++){d.pe_ctrl[r]=0;d.pe_data[r]=0;}}
 void step(bool inspect=true){
  d.request_enable=(rng()%4)?65535:uint16_t(rng());
  d.response_enable=(forceResponseBlock||cycle<responseBlockUntil)?0:((rng()%4)?65535:uint16_t(rng()));
  d.out_ready=(rng()%3)!=0;d.clk=0;d.eval();
  if(inspect){
   for(unsigned lane=0;lane<N;lane++)for(unsigned aligned=0;aligned<2;aligned++){
    unsigned first=kbase+2*N+(aligned?N-1:lane);
    bool valid=slice && cycle>=first && cycle<first+N;
    unsigned observed=aligned?d.aligned_valid:d.raw_valid;
    if(bool(observed&(1u<<lane))!=valid)fail(aligned?"aligned valid timing":"raw valid timing",lane);
    if(valid){unsigned beat=cycle-first;uint32_t got=aligned?d.aligned_bits[lane]:d.raw_bits[lane];
     if(got!=slice->partial[lane][beat])fail(aligned?"aligned partial":"raw partial",lane,beat,got,slice->partial[lane][beat]);
     if(aligned)alignedChecks++;else rawChecks++;
     if(lane==0&&beat==0){check((got&0x7fffffff)==0x3f804008u,"FP32 partial precision");precisionChecks++;}
    }
   }
   // Explicit first/last output stalls plus randomized stalls in between.
   if(d.out_valid&&d.out_index==0&&firstHold<9){d.out_ready=0;firstHold++;}
   if(d.out_valid&&d.out_index==15&&lastHold<11){d.out_ready=0;lastHold++;}
   d.eval();
   if(held){check(d.out_valid,"lost held output");check(d.out_index==heldIndex,"held index changed");for(unsigned l=0;l<N;l++)check(d.out_bits[l]==heldBits[l],"held bits changed");}
   held=d.out_valid&&!d.out_ready;heldIndex=d.out_index;
   for(unsigned l=0;l<N;l++)heldBits[l]=d.out_bits[l];
   if(held)outputStalls++;
   if(d.out_valid&&d.out_ready){check(active&&tile&&launched==tile->count,"unexpected/early tile output");check(d.out_index==received,"output beat order");
    for(unsigned l=0;l<N;l++){uint32_t expected=bits(tile->sums[l][received]);if(d.out_bits[l]!=expected)fail("full dimension score",l,received,d.out_bits[l],expected);outputChecks++;}
    received++;check(received<=N,"duplicate output");
   }
   check(!d.protocol_error,"capture protocol error");
   unsigned n=__builtin_popcount(unsigned(d.accepted_add));adds+=n;tileAdds+=n;
   if(!d.response_enable)responseBlocked++;
  }
  d.clk=1;d.eval();d.clk=0;d.eval();cycle++;
 }
 void reset(){
  d.begin_valid=0;d.reserve_valid=0;idle();slice=nullptr;active=false;tile=nullptr;held=false;
  forceResponseBlock=false;responseBlockUntil=0;d.flush=1;d.reset=1;
  for(unsigned i=0;i<4;i++)step(false);d.reset=0;
  // Production link registers are deliberately not reset. Drain stale tokens
  // without accepting them into capture; this is explicit, not hidden dropping.
  for(unsigned i=0;i<6*N;i++){idle();step(false);}
  d.flush=0;d.eval();check(!d.protocol_error,"reset/flush error");check(!d.out_valid,"stale output after reset");
 }
 void begin(Tile& t){tile=&t;active=true;received=0;launched=0;tileAdds=0;firstHold=0;lastHold=0;held=false;
  tileRawStart=rawChecks;tileAlignedStart=alignedChecks;
  d.slices=t.count;d.begin_valid=1;d.eval();check(d.begin_ready,"begin not ready");step();d.begin_valid=0;
 }
 // Return early only for intentional reset fixtures: 1=in-flight, 2=midcapture.
 void launch(unsigned index,unsigned abortAt=0){
  d.reserve_valid=1;unsigned guard=0;
  for(;;){d.eval();if(d.reserve_ready)break;idle();step();check(++guard<10000,"reserve timeout");}
  step();d.reserve_valid=0;launched++;slice=&tile->slices[index];
  unsigned start=cycle;kbase=start+2*N+4;unsigned end=kbase+3*N-1+N+1;
  if(index+1==tile->count)responseBlockUntil=end+40;
  for(;cycle<end;){
   idle();
   if(cycle<start+N){d.pe_valid=65535;for(unsigned r=0;r<N;r++){d.pe_ctrl[r]=1u<<6;d.pe_data[r]=half(slice->q[N-1-(cycle-start)][r]);}}
   for(unsigned r=0;r<N;r++){unsigned rowBase=kbase+2*(N-1-r);if(cycle>=rowBase&&cycle<rowBase+N){d.pe_valid|=1u<<r;d.pe_ctrl[r]=(1u<<8)|(1u<<4);d.pe_data[r]=half(slice->k[cycle-rowBase][r]);}}
   step();
   if(abortAt==1&&cycle==kbase+8)return;
   if(abortAt==2&&cycle==kbase+3*N-1+7)return;
  }
  idle();slice=nullptr;
 }
 void finish(){unsigned guard=0;while(received<N){idle();step();check(++guard<100000,"output timeout");}
  check(tileAdds==256*(tile->count-1),"arithmetic request count");
  check(rawChecks-tileRawStart==256*tile->count,"exact raw partial count");
  check(alignedChecks-tileAlignedStart==256*tile->count,"exact aligned partial count");
  std::printf("tile d=%u words=256 real_adds=%u cycle=%u\n",tile->count*16,tileAdds,cycle);
  active=false;tile=nullptr;for(unsigned i=0;i<16;i++){idle();step();}
 }
};
int main(){
 if(std::fegetround()!=FE_TONEAREST||sizeof(float)!=4){std::fprintf(stderr,"oracle requires binary32 round-to-nearest\n");return 1;}
 Bench b;b.reset();Tile a=make_tile(4,3),z=make_tile(8,19),c=make_tile(4,27),one=make_tile(1,11);
 b.check(bits(a.sums[2][2])==0x3b001000u,"retained low-bit fixture oracle");
 b.check(bits(a.sums[3][3])==0u,"ordered FP32 rounding fixture oracle");
 // Reset while tokens are in-flight, while capture contains a partial tile,
 // and while actual FMA results are pending. Every recovery reuses this DUT.
 for(unsigned scenario=1;scenario<=3;scenario++){
  b.begin(a);
  if(scenario<3)b.launch(0,scenario);
  else {b.launch(0);b.forceResponseBlock=true;b.launch(1);unsigned guard=0;
   // First slice performs no adds. With responses blocked before slice 1,
   // a sampled accepted request proves a real result is still pending.
   while(b.tileAdds==0){b.idle();b.step();b.check(++guard<10000,"no sampled adder handshake before reset");}
   b.check(b.d.response_enable==0,"reset fixture response was not blocked");
  }
  b.reset();
 }
 // A/B/A checks descriptor size and score state do not leak across tasks.
 for(Tile* t:{&a,&z,&a,&c,&z,&c,&one}){b.begin(*t);for(unsigned s=0;s<t->count;s++)b.launch(s);b.finish();}
 b.check(b.outputChecks==7*256,"completed word coverage");
 b.check(b.outputStalls>=7*20,"missing output backpressure coverage");
 b.check(b.responseBlocked>0,"missing adder response backpressure");
 std::printf("PASS: real 16x16 mesh -> aligned capture -> real FP32 slice accumulation; %u raw partial checks, %u aligned partial checks, %u final words, %u precision checks, %u accepted adds incl reset fixtures, %u output stall cycles, %u cycles; d16/d64/d128, A/B/A, reset in-flight/capture/pending-FMA\n",b.rawChecks,b.alignedChecks,b.outputChecks,b.precisionChecks,b.adds,b.outputStalls,b.cycle);
}
