#include "Vcontroller_score_finalize.h"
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
struct Desc { uint32_t qb,qe,kb,kv; bool causal; };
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
// Cycle convention: inspect combinational signals immediately before rising
// edge `cycle`. A command handshakes on that edge. Expectations originate at
// that handshake; the host never supplies PE control or delayed PE data.
#include <map>
struct ExpectedRead { unsigned addr; bool dot; };
struct ExpectedPE { uint16_t valid=0; std::array<uint16_t,N> data{};std::array<uint16_t,N> ctrl{}; };
struct ExpectedScore { uint16_t valid=0;std::array<uint32_t,N> bits{}; };
struct Bench {
 Vcontroller_score_finalize d;std::mt19937 rng{19607};unsigned cycle=0;
 std::array<std::array<uint16_t,N>,512> memory{};
 std::map<unsigned,ExpectedRead> reads;
 std::map<unsigned,ExpectedPE> pes;
 std::map<unsigned,ExpectedScore> raws,aligned;
 unsigned readChecks=0,dataChecks=0,peChecks=0,rawChecks=0,alignedChecks=0,outputChecks=0,precisionChecks=0;
 unsigned doneChecks=0,rejectChecks=0;
 unsigned maxChecks=0, maskChecks=0, descriptorChecks=0, finalizerBlockedChecks=0;
 unsigned adds=0,tileAdds=0,received=0,launched=0,outputStalls=0,blockedChecks=0,noCreditChecks=0,commands=0,writes=0;
 bool forceResponseBlock=false,held=false,active=false;
 unsigned responseBlockUntil=0,firstHold=0,lastHold=0;
 std::array<uint32_t,N> heldBits{};unsigned heldIndex=0;
 Tile* tile=nullptr;
 Desc desc{};
 std::array<std::array<uint32_t,N>,N> expectedScores{};
 std::array<uint16_t,N> expectedKeep{};
 std::array<uint32_t,N> expectedMax{};
 uint16_t expectedMaxValid=0,heldKeep=0,heldMaxValid=0;
 std::array<uint32_t,N> heldMax{};
 void set_desc(const Desc& p,unsigned dim) { d.head_dim=dim;d.causal=p.causal;d.query_base=p.qb;d.query_end=p.qe;d.key_base=p.kb;d.kv_length=p.kv; }
 void oracle(Tile& t,const Desc& p) {
  expectedScores={};expectedKeep={};expectedMax={};expectedMaxValid=0;
  float factor=static_cast<float>(1.0/std::sqrt(double(16*t.count)));
  std::array<float,N> maximum{};
  for(unsigned j=0;j<N;j++)for(unsigned l=0;l<N;l++) {
   uint64_t q=uint64_t(p.qb)+l,k=uint64_t(p.kb)+j;
   if(!(q<p.qe && k<p.kv && (!p.causal || k<=q)))continue;
   float score=std::fma(t.sums[l][j],factor,0.0f);
   expectedScores[j][l]=bits(score);expectedKeep[j]|=1u<<l;
   if(!(expectedMaxValid&(1u<<l)) || score>maximum[l]) { maximum[l]=score;expectedMax[l]=bits(score); }
   expectedMaxValid|=1u<<l;
  }
 }
 void fail(const char* what,unsigned lane=0,unsigned beat=0,uint32_t got=0,uint32_t expected=0){
  std::fprintf(stderr,"FAIL %s cycle=%u lane=%u beat=%u got=%08x expected=%08x\n",what,cycle,lane,beat,got,expected);std::exit(1);
 }
 void check(bool ok,const char* s){if(!ok)fail(s);}
 void step(bool inspect=true){
  d.request_enable=(rng()%4)?65535:uint16_t(rng());
  d.response_enable=(forceResponseBlock||cycle<responseBlockUntil)?0:((rng()%4)?65535:uint16_t(rng()));
  d.out_ready=(rng()%3)!=0;d.clk=0;d.eval();
  if(inspect){
   if(d.tile_done){check(received==16,"tile_done before final output handshake");doneChecks++;}
   auto rd=reads.find(cycle);check(bool(d.read_valid)==(rd!=reads.end()),"SRAM read valid timing");
   if(rd!=reads.end()){if(d.read_addr!=rd->second.addr)fail("SRAM read address",0,0,d.read_addr,rd->second.addr);readChecks++;}
   // BankedSRAM synchronous data is checked at request+1, independently of
   // the subsequent InputDelayer and the extra post-delayer register.
   auto prev=reads.find(cycle-1);
   if(prev!=reads.end())for(unsigned r=0;r<N;r++){
    uint16_t want=memory[prev->second.addr][r];
    if(d.read_data[r]!=want)fail("synchronous SRAM data",r,prev->second.addr,d.read_data[r],want);dataChecks++;
   }
   auto pe=pes.find(cycle);uint16_t wantValid=pe==pes.end()?0:pe->second.valid;
   if(d.pe_valid!=wantValid)fail("PE control wavefront valid",0,0,d.pe_valid,wantValid);
   for(unsigned r=0;r<N;r++)if(wantValid&(1u<<r)){
    if(d.pe_ctrl[r]!=pe->second.ctrl[r])fail("PE control",r,0,d.pe_ctrl[r],pe->second.ctrl[r]);
    if(d.pe_data[r]!=pe->second.data[r])fail("InputDelayer data wavefront",r,0,d.pe_data[r],pe->second.data[r]);peChecks++;
   }
   for(unsigned a=0;a<2;a++){
    auto& events=a?aligned:raws;auto e=events.find(cycle);unsigned v=e==events.end()?0:e->second.valid;
    unsigned got=a?d.aligned_valid:d.raw_valid;if(got!=v)fail(a?"aligned valid":"raw valid",0,0,got,v);
    if(e!=events.end())for(unsigned l=0;l<N;l++)if(v&(1u<<l)){
     uint32_t value=a?d.aligned_bits[l]:d.raw_bits[l];if(value!=e->second.bits[l])fail(a?"aligned score":"raw score",l,0,value,e->second.bits[l]);
     if(a)alignedChecks++;else rawChecks++;
     if((value&0x7fffffff)==0x3f804008u)precisionChecks++;
    }
   }
   if(d.out_valid&&d.out_index==0&&firstHold<9){d.out_ready=0;firstHold++;}
   if(d.out_valid&&d.out_index==15&&lastHold<11){d.out_ready=0;lastHold++;}d.eval();
   if(held){check(d.out_valid,"held output lost");check(d.out_index==heldIndex,"held index changed");check(d.out_keep==heldKeep&&d.max_valid==heldMaxValid,"held mask/max valid changed");for(unsigned l=0;l<N;l++)check(d.max_bits[l]==heldMax[l],"held maximum changed");for(unsigned l=0;l<N;l++)check(d.out_bits[l]==heldBits[l],"held bits changed");}
   held=d.out_valid&&!d.out_ready;heldIndex=d.out_index;heldKeep=d.out_keep;heldMaxValid=d.max_valid;for(unsigned l=0;l<N;l++)heldMax[l]=d.max_bits[l];
   for(unsigned l=0;l<N;l++)heldBits[l]=d.out_bits[l];if(held)outputStalls++;
   if(active&&received<N){check(d.busy,"task retired before final output");check(!d.begin_ready,"new task ready while active");check(!d.write_ready,"scratchpad writable while active");}
   if(d.out_valid){
    check(!d.ctrl_busy,"controller unexpectedly active during final output");
    check(!d.cmd_ready&&!d.reserve_ready&&!d.begin_ready&&!d.write_ready,"finalizer pending admitted new work");finalizerBlockedChecks++;
    check(d.out_keep==expectedKeep[received],"absolute causal/padding keep mismatch");maskChecks++;
    check(d.max_valid==expectedMaxValid,"max valid mismatch");
    for(unsigned l=0;l<N;l++){if(d.max_bits[l]!=expectedMax[l])fail("scaled masked maximum",l,received,d.max_bits[l],expectedMax[l]);maxChecks++;}
   }
   if(d.out_valid&&d.out_ready){check(active&&tile&&launched==tile->count,"unexpected/early final score");check(d.out_index==received,"final score index");
    for(unsigned l=0;l<N;l++){uint32_t want=expectedScores[received][l];if(d.out_bits[l]!=want)fail("scaled/masked full-d score",l,received,d.out_bits[l],want);outputChecks++;}received++;
   }
   check(!d.protocol_error,"capture protocol error");unsigned n=__builtin_popcount(unsigned(d.accepted_add));adds+=n;tileAdds+=n;
  }
  d.clk=1;d.eval();d.clk=0;d.eval();cycle++;
 }
 void reset(){
  d.begin_valid=0;d.reserve_valid=0;d.cmd_valid=0;d.write_valid=0;set_desc({0,16,0,16,false},16);
  active=false;tile=nullptr;held=false;forceResponseBlock=false;responseBlockUntil=0;
  reads.clear();pes.clear();raws.clear();aligned.clear();d.flush=1;d.reset=1;
  for(unsigned i=0;i<4;i++)step(false);d.reset=0;
  for(unsigned i=0;i<6*N;i++)step(false);
  d.flush=0;d.eval();check(!d.protocol_error&&!d.out_valid&&!d.busy,"reset flush");
 }
 void preload(Tile& t){
  check(!d.busy,"preload busy");
  for(unsigned s=0;s<t.count;s++)for(unsigned j=0;j<N;j++)for(unsigned kind=0;kind<2;kind++){
   unsigned addr=s*32+kind*16+j;
   for(unsigned r=0;r<N;r++){memory[addr][r]=half(kind?t.slices[s].k[j][r]:t.slices[s].q[N-1-j][r]);d.write_data[r]=memory[addr][r];}
   d.write_addr=addr;d.write_valid=1;d.eval();check(d.write_ready,"SRAM write backpressure");step();writes++;
  }
  d.write_valid=0;step();
 }
 void begin(Tile& t,const Desc& p){
  desc=p;oracle(t,p);
  tile=&t;received=0;launched=0;tileAdds=0;firstHold=0;lastHold=0;held=false;
  set_desc(p,t.count*16);d.begin_valid=1;d.eval();check(d.begin_ready,"begin not ready");step();d.begin_valid=0;active=true;
  // Poison every live descriptor field after the accepted begin. Capture slice
  // count, scale and masking must all use the same latched original descriptor.
  set_desc({UINT32_MAX,0,UINT32_MAX,0,!p.causal},7);descriptorChecks++;
  // Controller is genuinely idle: denial cannot be explained by its fixed
  // schedule. No reserve has handshaken, so a dot must not issue any SRAM read.
  d.cmd_valid=1;d.cmd_dot=1;d.cmd_addr=16;d.eval();
  check(!d.ctrl_busy&&!d.cmd_ready,"dot admitted without capture credit");
  step();noCreditChecks++;d.cmd_valid=0;
 }
 unsigned command(bool dot,unsigned index){
  unsigned addr=index*32+(dot?16:0);d.cmd_valid=1;d.cmd_dot=dot;d.cmd_addr=addr;
  unsigned guard=0;for(;;){d.eval();if(d.cmd_ready)break;step();check(++guard<20000,"command readiness timeout");}
  unsigned base=cycle+2;
  for(unsigned j=0;j<N;j++){
   reads.emplace(base+j,ExpectedRead{addr+j,dot});
   for(unsigned r=0;r<N;r++){
    unsigned at=base+2+j+(dot?2*(N-1-r):0);auto& p=pes[at];check(!(p.valid&(1u<<r)),"PE expected overlap");
    p.valid|=1u<<r;p.ctrl[r]=dot?((1u<<8)|(1u<<4)):(1u<<6);p.data[r]=memory[addr+j][r];
   }
   if(dot)for(unsigned c=0;c<N;c++){
    unsigned a=base+2+2*N+j+c;auto& raw=raws[a];raw.valid|=1u<<c;raw.bits[c]=tile->slices[index].partial[c][j];
    auto& al=aligned[base+2+3*N-1+j];al.valid|=1u<<c;al.bits[c]=tile->slices[index].partial[c][j];
   }
  }
  if(dot)launched++;commands++;step();d.cmd_valid=0;return base;
 }
 void launch(unsigned index){
  command(false,index);
  d.reserve_valid=1;unsigned guard=0;
  for(;;){d.eval();if(d.reserve_ready)break;step();check(++guard<100000,"reserve timeout");}
  step();d.reserve_valid=0;
  // The final slice must not release task ownership while its real FMA
  // responses are withheld, even though fixed-cycle controller work is done.
  bool last=index+1==tile->count;if(last&&index)forceResponseBlock=true;
  unsigned readBase=command(true,index),end=readBase+2+3*N-1+N+1;
  while(cycle<end)step();
  if(last&&index){
   d.cmd_valid=1;d.cmd_dot=0;d.cmd_addr=0;d.begin_valid=1;d.write_valid=1;
   for(unsigned i=0;i<80;i++){
    d.eval();check(!d.cmd_ready&&!d.begin_ready&&!d.write_ready&&d.busy,"pending response admitted new work");
    if(!d.ctrl_busy)blockedChecks++;step();
   }
   d.cmd_valid=0;d.begin_valid=0;d.write_valid=0;forceResponseBlock=false;
  }
 }
 void reject(const Desc& p,unsigned dim){
  reset();set_desc(p,dim);d.begin_valid=1;d.eval();check(d.begin_ready,"invalid descriptor must be consumed for diagnostic");
  step(false);d.begin_valid=1;d.cmd_valid=1;d.reserve_valid=1;d.write_valid=1;
  for(unsigned i=0;i<8;i++){
   d.eval();check(d.protocol_error&&d.busy&&!d.begin_ready&&!d.cmd_ready&&!d.reserve_ready&&!d.write_ready&&!d.out_valid&&!d.tile_done,"invalid descriptor not fail-stop");step(false);
  }
  rejectChecks++;reset();
 }
 void finish(){
  // Present actual competing transactions during final output, rather than
  // merely observing readiness with valid low.
  d.begin_valid=1;d.cmd_valid=1;d.cmd_dot=0;d.cmd_addr=0;d.write_valid=1;d.reserve_valid=1;
  unsigned guard=0;while(received<N){step();check(++guard<100000,"final output timeout");}
  d.begin_valid=0;d.cmd_valid=0;d.write_valid=0;d.reserve_valid=0;
  check(tileAdds==256*(tile->count-1),"real adder count");active=false;tile=nullptr;
  for(unsigned i=0;i<16;i++)step();check(!d.busy,"busy did not release");
 }
};
int main(){
 if(std::fegetround()!=FE_TONEAREST||sizeof(float)!=4)return 1;
 Bench b;b.reset();Tile a=make_tile(4,3),z=make_tile(8,19),c=make_tile(4,27),one=make_tile(1,11);
 b.check(bits(a.sums[2][2])==0x3b001000u,"precision fixture");b.check(bits(a.sums[3][3])==0,"ordered add fixture");
 unsigned slices=0,tiles=0;
 // Every size exercises full noncausal, causal triangle, and a partial/decode
 // boundary; future-only and no-query tiles ensure masked zero cannot win max.
 const std::array<Desc,7> cases{{{0,16,0,16,false},{0,16,0,16,true},
   {7,12,0,9,true},{64,65,64,65,true},{0,16,16,32,true},
   {0,0,0,16,false},{48,64,64,69,false}}};
 for(Tile* t:{&one,&a,&z})for(const Desc& p:cases){
  unsigned before=b.outputChecks;b.preload(*t);b.begin(*t,p);for(unsigned s=0;s<t->count;s++)b.launch(s);b.finish();slices+=t->count;tiles++;
  b.check(b.outputChecks-before==256,"tile output coverage");std::printf("tile d=%u causal=%u q=[%u,%u) key_base=%u kv=%u passed cycle=%u\n",t->count*16,p.causal,p.qb,p.qe,p.kb,p.kv,b.cycle);
 }
 // A repeated earlier dimension after d128 checks descriptor/accumulator reuse.
 b.preload(a);b.begin(a,cases[1]);for(unsigned s=0;s<a.count;s++)b.launch(s);b.finish();slices+=a.count;tiles++;
 // Negative-only dot scores with partial key padding: masked zero must never
 // replace the true negative maximum for any valid query row.
 Tile negative=make_tile(1,0);
 for(unsigned l=0;l<N;l++)for(unsigned r=0;r<N;r++){
  negative.slices[0].q[l][r]=r==0?1.0f:0.0f;
  negative.slices[0].k[l][r]=r==0?-float(l+1):0.0f;
 }
 for(unsigned l=0;l<N;l++)for(unsigned j=0;j<N;j++){
  negative.sums[l][j]=-float(j+1);negative.slices[0].partial[l][j]=bits(-float(j+1));
 }
 b.preload(negative);b.begin(negative,{0,13,0,5,false});b.launch(0);b.finish();slices++;tiles++;
 b.check(b.doneChecks==tiles,"exact one completion pulse per tile");
 b.reject({0,16,0,16,false},32);b.reject({8,7,0,16,false},16);
 b.reject({UINT32_MAX-14,UINT32_MAX,0,16,true},64);
 b.reject({0,16,UINT32_MAX-14,UINT32_MAX,true},128);
 b.check(b.rejectChecks==4,"invalid descriptor rejection coverage");
 b.check(b.rawChecks==256*slices&&b.alignedChecks==256*slices,"exact mesh token counts");
 b.check(b.readChecks==32*slices&&b.dataChecks==512*slices&&b.peChecks==512*slices,"SRAM/delayer counts");
 b.check(b.noCreditChecks==tiles&&b.outputChecks==256*tiles&&b.precisionChecks>0&&b.blockedChecks>=1200&&b.outputStalls>=20*tiles,"coverage");
 b.check(b.descriptorChecks==tiles&&b.finalizerBlockedChecks>=36*tiles&&b.maskChecks>=16*tiles&&b.maxChecks==16*b.maskChecks,"finalizer coverage");
 std::printf("PASS: %u tiles; production controller + BankedSRAM + InputDelayer + 16x16 mesh + FP32 capture + scale/mask/max; %u commands, %u writes, %u reads, %u SRAM data checks, %u PE wavefront checks, %u raw, %u aligned, %u final scores, %u adds, %u max checks, %u mask checks, %u poisoned descriptors, %u blocked final-response cycles, %u blocked finalizer-output cycles, %u no-credit rejections, %u invalid descriptors, %u done pulses, %u cycles; d16/d64/d128, absolute causal/padding/decode and empty rows, backpressure and no early task retirement; no softmax/PV\n",tiles,b.commands,b.writes,b.readChecks,b.dataChecks,b.peChecks,b.rawChecks,b.alignedChecks,b.outputChecks,b.adds,b.maxChecks,b.maskChecks,b.descriptorChecks,b.blockedChecks,b.finalizerBlockedChecks,b.noCreditChecks,b.rejectChecks,b.doneChecks,b.cycle);
}
