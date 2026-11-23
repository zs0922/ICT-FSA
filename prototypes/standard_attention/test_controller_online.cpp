#include "Vcontroller_online_softmax.h"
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
static constexpr unsigned pieces=64;
float val(uint32_t u){float x;std::memcpy(&x,&u,4);return x;}
static uint32_t pwl_exp(float score,float maximum){
 float delta=std::fma(maximum,-1.0f,score);
 float x=std::fma(delta,val(0x3fb8aa3bu),0.0f);
 if(x==0)return bits(1.0f);if(x<=-126)return 0;
 if(!(x<0)){std::fprintf(stderr,"invalid positive exponent oracle\n");std::exit(1);}
 int integral=int(x);float frac=x-float(integral);
 if(frac==0)return bits(std::ldexp(1.0f,integral));
 unsigned part=unsigned(-frac*pieces);unsigned idx=pieces-1-part;
 double step=1.0/double(pieces);double x0=-1.0+double(idx)/pieces,x1=x0+step;
 float slope=float((std::exp2(x1)-std::exp2(x0))/step);
 float intercept;
 double exact_slope=(std::exp2(x1)-std::exp2(x0))/step;
 intercept=float(std::exp2(x0)-exact_slope*x0);
 return bits(std::ldexp(std::fma(frac,slope,intercept),integral));
}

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
 Vcontroller_online_softmax d;std::mt19937 rng{19607};unsigned cycle=0;
 std::array<std::array<uint16_t,N>,512> memory{};
 std::map<unsigned,ExpectedRead> reads;
 std::map<unsigned,ExpectedPE> pes;
 std::map<unsigned,ExpectedScore> raws,aligned;
 unsigned readChecks=0,dataChecks=0,peChecks=0,rawChecks=0,alignedChecks=0,outputChecks=0,precisionChecks=0;
 unsigned doneChecks=0,rejectChecks=0;
 unsigned scoreChecks=0,scoreReceived=0,stateChecks=0,historyTiles=0; bool freshTile=true;
 double worstExp=0,worstDen=0;
 std::array<uint32_t,N> histMax{},histDen{},nextMax{},nextDen{},alpha{};
 std::array<double,N> idealDen{},nextIdeal{};
 std::array<std::array<uint32_t,N>,N> weights{};
 uint16_t histValid=0,nextValid=0;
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
 std::array<uint32_t,N> heldMax{},heldAlpha{},heldDen{};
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
 void online_oracle(bool fresh) {
  freshTile=fresh;nextValid=expectedMaxValid|(fresh?0:histValid);nextMax={};nextDen={};alpha={};weights={};nextIdeal={};
  for(unsigned l=0;l<N;l++){
   bool old=!fresh&&(histValid&(1u<<l)),now=expectedMaxValid&(1u<<l);
   nextMax[l]=old?histMax[l]:expectedMax[l];
   if(now&&(!old||val(expectedMax[l])>val(nextMax[l])))nextMax[l]=expectedMax[l];
   if(!(nextValid&(1u<<l)))nextMax[l]=0;
   alpha[l]=old?pwl_exp(val(histMax[l]),val(nextMax[l])):0;
   float den=std::fma(old?val(histDen[l]):0.0f,val(alpha[l]),0.0f);
   nextIdeal[l]=old?idealDen[l]*std::exp(double(val(histMax[l]))-val(nextMax[l])):0;
   for(unsigned j=0;j<N;j++){
    if(expectedKeep[j]&(1u<<l)){
     weights[j][l]=pwl_exp(val(expectedScores[j][l]),val(nextMax[l]));
     double exact=std::exp(double(val(expectedScores[j][l]))-val(nextMax[l]));
     nextIdeal[l]+=exact;
     if(exact>=1e-37)worstExp=std::max(worstExp,std::fabs(val(weights[j][l])-exact)/exact);
    }
    den=std::fma(den,1.0f,val(weights[j][l]));
   }
   nextDen[l]=bits(den);
   double err=nextIdeal[l]>0?std::fabs(den-nextIdeal[l])/nextIdeal[l]:std::fabs(den);
   worstDen=std::max(worstDen,err);check(err<0.002,"ideal denominator relative bound");
  }
  check(worstExp<0.00005,"ideal exponent relative bound");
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
   if(held){for(unsigned l=0;l<N;l++)check(d.alpha_bits[l]==heldAlpha[l]&&d.denominator_bits[l]==heldDen[l],"held online state changed");check(d.out_valid,"held output lost");check(d.out_index==heldIndex,"held index changed");check(d.out_keep==heldKeep&&d.max_valid==heldMaxValid,"held mask/max valid changed");for(unsigned l=0;l<N;l++)check(d.max_bits[l]==heldMax[l],"held maximum changed");for(unsigned l=0;l<N;l++)check(d.out_bits[l]==heldBits[l],"held bits changed");}
   held=d.out_valid&&!d.out_ready;heldIndex=d.out_index;heldKeep=d.out_keep;heldMaxValid=d.max_valid;for(unsigned l=0;l<N;l++){heldMax[l]=d.max_bits[l];heldAlpha[l]=d.alpha_bits[l];heldDen[l]=d.denominator_bits[l];}
   for(unsigned l=0;l<N;l++)heldBits[l]=d.out_bits[l];if(held)outputStalls++;
   if(active&&received<N){check(d.busy,"task retired before final output");check(!d.begin_ready,"new task ready while active");check(!d.write_ready,"scratchpad writable while active");}
   if(d.score_valid){
    check(scoreReceived<N&&d.score_index==scoreReceived,"scaled probe index");
    check(d.score_keep==expectedKeep[scoreReceived]&&d.tile_max_valid==expectedMaxValid,"scaled probe mask/max-valid");
    for(unsigned l=0;l<N;l++){
     if(d.score_bits[l]!=expectedScores[scoreReceived][l])fail("scaled probe score",l,scoreReceived,d.score_bits[l],expectedScores[scoreReceived][l]);
     if(d.tile_max_bits[l]!=expectedMax[l])fail("scaled probe maximum",l,scoreReceived,d.tile_max_bits[l],expectedMax[l]);
    }
    if(d.score_ready){scoreChecks+=16;scoreReceived++;}
   }
   if(d.out_valid){
    check(!d.ctrl_busy,"controller unexpectedly active during final output");
    check(!d.cmd_ready&&!d.reserve_ready&&!d.begin_ready&&!d.write_ready,"finalizer pending admitted new work");finalizerBlockedChecks++;
    check(d.out_keep==expectedKeep[received],"absolute causal/padding keep mismatch");maskChecks++;
    check(d.max_valid==nextValid,"max valid mismatch");
    for(unsigned l=0;l<N;l++){if(d.max_bits[l]!=nextMax[l]&&((d.max_bits[l]&0x7fffffff)||(nextMax[l]&0x7fffffff)))fail("online maximum",l,received,d.max_bits[l],nextMax[l]);if(d.alpha_bits[l]!=alpha[l])fail("online alpha",l,received,d.alpha_bits[l],alpha[l]);if(d.denominator_bits[l]!=nextDen[l])fail("online denominator",l,received,d.denominator_bits[l],nextDen[l]);maxChecks++;stateChecks++;}
   }
   if(d.out_valid&&d.out_ready){check(active&&tile&&launched==tile->count,"unexpected/early final score");check(d.out_index==received,"final score index");
    for(unsigned l=0;l<N;l++){uint32_t want=weights[received][l];if(d.out_bits[l]!=want)fail("online PWL weight",l,received,d.out_bits[l],want);outputChecks++;}received++;
   }
   check(!d.protocol_error,"capture protocol error");unsigned n=__builtin_popcount(unsigned(d.accepted_add));adds+=n;tileAdds+=n;
  }
  d.clk=1;d.eval();d.clk=0;d.eval();cycle++;
 }
 void reset(){
  d.fresh=1;histMax={};histDen={};histValid=0;idealDen={};d.begin_valid=0;d.reserve_valid=0;d.cmd_valid=0;d.write_valid=0;set_desc({0,16,0,16,false},16);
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
 void begin(Tile& t,const Desc& p,bool fresh=true){
  desc=p;oracle(t,p);online_oracle(fresh);scoreReceived=0;d.fresh=fresh;
  tile=&t;received=0;launched=0;tileAdds=0;firstHold=0;lastHold=0;held=false;
  set_desc(p,t.count*16);d.begin_valid=1;d.eval();check(d.begin_ready,"begin not ready");step();d.begin_valid=0;active=true;
  // Poison every live descriptor field after the accepted begin. Capture slice
  // count, scale and masking must all use the same latched original descriptor.
  set_desc({UINT32_MAX,0,UINT32_MAX,0,!p.causal},7);d.fresh=!fresh;descriptorChecks++;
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
 void reject_context(const Desc& p,unsigned dim,bool noHistory=false){
  if(noHistory)reset();
  d.fresh=0;set_desc(p,dim);d.begin_valid=1;d.eval();check(d.begin_ready,"bad context must be consumed");step(false);
  d.cmd_valid=1;d.reserve_valid=1;d.write_valid=1;
  for(unsigned i=0;i<8;i++){
   d.eval();check(d.protocol_error&&d.busy&&!d.begin_ready&&!d.cmd_ready&&!d.reserve_ready&&!d.write_ready&&!d.out_valid&&!d.tile_done,"bad history context not fail-stop");step(false);
  }
  rejectChecks++;reset();
 }
 void finish(){
  // Present actual competing transactions during final output, rather than
  // merely observing readiness with valid low.
  d.begin_valid=1;d.cmd_valid=1;d.cmd_dot=0;d.cmd_addr=0;d.write_valid=1;d.reserve_valid=1;
  unsigned guard=0;while(received<N){step();check(++guard<100000,"final output timeout");}
  d.begin_valid=0;d.cmd_valid=0;d.write_valid=0;d.reserve_valid=0;
  check(tileAdds==256*(tile->count-1),"real adder count");check(scoreReceived==16,"scaled probe missing beats");histMax=nextMax;histDen=nextDen;histValid=nextValid;idealDen=nextIdeal;if(!freshTile)historyTiles++;active=false;tile=nullptr;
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
 // Real SRAM/mesh runs across consecutive key tiles with retained online state.
 for(unsigned count:{1u,4u,8u})for(bool causal:{false,true}){
  unsigned length=count==1&&!causal?64:4;
  for(unsigned k=0;k<length;k++){
   Tile stream=make_tile(count,41+k),fixedQuery=make_tile(count,41);
   // One online context represents the same Q rows across every key tile.
   // K varies with the key tile; recompute from these actual SRAM operands.
   for(unsigned l=0;l<N;l++)for(unsigned j=0;j<N;j++)stream.sums[l][j]=0;
   for(unsigned slice=0;slice<count;slice++){
    for(unsigned l=0;l<N;l++)for(unsigned r=0;r<N;r++)stream.slices[slice].q[l][r]=fixedQuery.slices[slice].q[l][r];
    for(unsigned l=0;l<N;l++)for(unsigned j=0;j<N;j++){
     float v=0;for(int r=N-1;r>=0;r--)v=std::fma(stream.slices[slice].q[l][r],stream.slices[slice].k[j][r],v);
     stream.slices[slice].partial[l][j]=bits(v);stream.sums[l][j]=slice==0?v:std::fma(stream.sums[l][j],1.0f,v);
    }
   }
   Desc p{causal?24u:0u,causal?25u:13u,k*16,length*16-3,causal};
   b.preload(stream);b.begin(stream,p,k==0);for(unsigned s=0;s<count;s++)b.launch(s);b.finish();slices+=count;tiles++;
  }
 }
 b.check(b.historyTiles>=78,"history continuation coverage");
 b.check(b.doneChecks==tiles,"exact one completion pulse per tile");
 b.reject({0,16,0,16,false},32);b.reject({8,7,0,16,false},16);
 b.reject({UINT32_MAX-14,UINT32_MAX,0,16,true},64);
 b.reject({0,16,UINT32_MAX-14,UINT32_MAX,true},128);
 // Each mutation starts with a genuinely completed real tile, then must fail
 // without SRAM work or leaked online outputs. Old context is not implicit.
 b.reject_context({0,16,0,64,false},16,true);
 for(unsigned bad=0;bad<7;bad++){
  Desc p{0,16,0,64,false};b.preload(one);b.begin(one,p,true);b.launch(0);b.finish();slices++;tiles++;
  p.kb=16;unsigned dim=16;
  if(bad==0)p.qb=1;if(bad==1)p.qe=15;if(bad==2)dim=64;
  if(bad==3)p.causal=true;if(bad==4)p.kv=63;if(bad==5)p.kb=32;if(bad==6)p.kb=0;
  b.reject_context(p,dim);
 }
 b.check(b.rejectChecks==12,"invalid descriptor/context rejection coverage");
 b.check(b.doneChecks==tiles,"exact completion count including context fixtures");
 b.check(b.rawChecks==256*slices&&b.alignedChecks==256*slices,"exact mesh token counts");
 b.check(b.readChecks==32*slices&&b.dataChecks==512*slices&&b.peChecks==512*slices,"SRAM/delayer counts");
 b.check(b.noCreditChecks==tiles&&b.outputChecks==256*tiles&&b.precisionChecks>0&&b.blockedChecks>=1200&&b.outputStalls>=20*tiles,"coverage");
 b.check(b.descriptorChecks==tiles&&b.finalizerBlockedChecks>=36*tiles&&b.maskChecks>=16*tiles&&b.maxChecks==16*b.maskChecks,"finalizer coverage");
 b.check(b.scoreChecks==256*tiles,"scaled probe coverage");
 std::printf("ONLINE: %u continuation tiles, %u scaled score checks, %u online state checks; max true-exp relative error %.9g, ideal denominator relative error %.9g\n",b.historyTiles,b.scoreChecks,b.stateChecks,b.worstExp,b.worstDen);
 std::printf("PASS: %u tiles; production controller + BankedSRAM + InputDelayer + 16x16 mesh + FP32 capture + scale/mask/max + online64; %u commands, %u writes, %u reads, %u SRAM data checks, %u PE wavefront checks, %u raw, %u aligned, %u final scores, %u adds, %u max checks, %u mask checks, %u poisoned descriptors, %u blocked final-response cycles, %u blocked finalizer-output cycles, %u no-credit rejections, %u invalid descriptors, %u done pulses, %u cycles; d16/d64/d128, absolute causal/padding/decode and empty rows, backpressure and no early task retirement; no PV/normalization\n",tiles,b.commands,b.writes,b.readChecks,b.dataChecks,b.peChecks,b.rawChecks,b.alignedChecks,b.outputChecks,b.adds,b.maxChecks,b.maskChecks,b.descriptorChecks,b.blockedChecks,b.finalizerBlockedChecks,b.noCreditChecks,b.rejectChecks,b.doneChecks,b.cycle);
}
