#include "Vwriteback_controller_attention.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <cfenv>
#include <random>
#include <vector>
#include <algorithm>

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

float nr(float x){int e;float m=std::frexp(x,&e)*2;--e;float r=.75f;for(unsigned j=0;j<9;j++){float p=std::fma(-m,r,2.f);r=std::fma(r,p,0.f);}return std::ldexp(r,-e);}
using Row=std::array<uint32_t,16>;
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
 Vwriteback_controller_attention d;std::mt19937 rng{19607};unsigned cycle=0;
 std::array<std::array<uint16_t,N>,512> memory{};
 std::map<unsigned,ExpectedRead> reads;
 std::map<unsigned,ExpectedPE> pes;
 std::map<unsigned,ExpectedScore> raws,aligned;
 unsigned readChecks=0,dataChecks=0,peChecks=0,rawChecks=0,alignedChecks=0,outputChecks=0,precisionChecks=0;
 unsigned doneChecks=0,rejectChecks=0;
 uint64_t valueAddress=0x1fc0,burstAddress=0;bool busOutstanding=false,busPending=false,heldAR=false;unsigned busBeats=0,busPos=0,busRequested=0,busReturned=0,axiBursts=0,axiWords=0;uint64_t heldARAddress=0;unsigned heldARLen=0;bool badMemoryResponse=false;
 uint64_t outputAddress=0x3fc0;unsigned writtenBeats=0,burstWritten=0,writeBursts=0,writeWords=0,acceptedB=0,successfulWriteJobs=0,successfulWriteWords=0;bool awAccepted=false,bPending=false,badWriteResponse=false;unsigned bDelay=0,failBAt=0,writeJobBs=0;bool heldAW=false,heldW=false;uint64_t oldAW=0;unsigned oldAWLen=0;std::array<uint32_t,8> oldW{};bool oldWLast=false;std::vector<uint32_t> outputMemory;unsigned wBeforeAW=0;
 unsigned valueDim=16,valuesSent=0,weightsReceived=0,numeratorsReceived=0,finalJobs=0;
 unsigned weightChecks=0,numeratorChecks=0;bool lastTile=true,completionSeen=false,allowFault=false,holdLast=false;
 std::vector<Row> valueData,histNum,nextNum,expectedOut;
 std::vector<std::array<double,N>> histIdealNum,nextIdealNum;
 double worstOutputAbs=0,worstOutputScaled=0;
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
  d.ar_ready=rng()%3!=0;if(busOutstanding&&!busPending&&rng()%4!=0)busPending=true;
  d.r_valid=busPending;d.r_last=busPos+1==busBeats;d.r_resp=badMemoryResponse&&busReturned==0?2:0;
  for(unsigned w=0;w<8;w++){unsigned wi=unsigned((burstAddress-valueAddress)/4)+busPos*8+w;d.r_data[w]=wi<valueData.size()*16?valueData[wi/16][wi%16]:0;}
  d.aw_ready=(rng()%4==0);d.w_ready=(rng()%3!=0);
  if(awAccepted&&burstWritten==std::min({16u,valueDim*2-writtenBeats,unsigned((4096-((outputAddress+uint64_t(writtenBeats)*32)&4095))/32)})&&!bPending){if(++bDelay>=9)bPending=true;}
  d.b_valid=bPending;d.b_resp=badWriteResponse&&writeJobBs==failBAt?2:0;
  d.out_ready=inspect&&((rng()%3)!=0);d.clk=0;d.eval();
  if(inspect){
   if(d.tile_done){check(!lastTile || (writtenBeats==valueDim*2&&!awAccepted&&!bPending&&!badWriteResponse),"tile_done before final successful B");check(received==(lastTile?valueDim:0)&&numeratorsReceived==valueDim,"tile_done before final result consumed");doneChecks++;completionSeen=true;d.begin_valid=0;d.cmd_valid=0;d.write_valid=0;d.reserve_valid=0;d.eval();}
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
   if(d.out_valid&&d.out_index==valueDim-1&&holdLast)d.out_ready=0;
   if(d.out_valid&&d.out_index==valueDim-1&&lastHold<11){d.out_ready=0;lastHold++;}d.eval();
   if(held){check(d.out_valid&&d.out_index==heldIndex,"held final index/valid changed");for(unsigned l=0;l<N;l++)check(d.out_bits[l]==heldBits[l],"held final bits changed");}
   held=d.out_valid&&!d.out_ready;heldIndex=d.out_index;for(unsigned l=0;l<N;l++)heldBits[l]=d.out_bits[l];if(held)outputStalls++;
   if(active&&!completionSeen){check(d.busy&&!d.begin_ready&&!d.write_ready,"task ownership released early");}
   if(d.score_valid){check(scoreReceived<N&&d.score_index==scoreReceived,"scaled probe index");check(d.score_keep==expectedKeep[scoreReceived]&&d.tile_max_valid==expectedMaxValid,"scaled probe mask/max");for(unsigned l=0;l<N;l++){if(d.score_bits[l]!=expectedScores[scoreReceived][l])fail("scaled score",l,scoreReceived,d.score_bits[l],expectedScores[scoreReceived][l]);if(d.tile_max_bits[l]!=expectedMax[l])fail("scaled maximum",l,scoreReceived,d.tile_max_bits[l],expectedMax[l]);}if(d.score_ready){scoreChecks+=16;scoreReceived++;}}
   if(d.weight_valid){check(weightsReceived<16&&d.weight_index==weightsReceived,"weight order");check(d.weight_keep==expectedKeep[weightsReceived]&&d.max_valid==nextValid,"online keep/valid");for(unsigned l=0;l<N;l++){check(d.alpha_bits[l]==alpha[l]&&d.denominator_bits[l]==nextDen[l],"online state");check(d.weight_bits[l]==weights[weightsReceived][l],"PWL weight");}if(d.weight_ready){weightsReceived++;weightChecks+=16;}}
   if(d.numerator_valid){check(numeratorsReceived<valueDim&&d.numerator_index==numeratorsReceived,"numerator order");for(unsigned l=0;l<N;l++)if(d.numerator_bits[l]!=nextNum[numeratorsReceived][l])fail("PV recurrence",l,numeratorsReceived,d.numerator_bits[l],nextNum[numeratorsReceived][l]);if(d.numerator_ready){numeratorsReceived++;numeratorChecks+=16;}}
   if(d.out_valid){check(lastTile,"non-final key tile leaked attention output");check(received<valueDim&&d.out_index==received,"attention output order");check(!d.cmd_ready&&!d.reserve_ready&&!d.begin_ready&&!d.write_ready,"output pending admitted competing work");finalizerBlockedChecks++;
    for(unsigned l=0;l<N;l++){float got=val(d.out_bits[l]),want=val(expectedOut[received][l]);check(std::isfinite(got),"nonfinite final output");double err=std::fabs(double(got)-want);check(err<=5e-7*std::max(1.,std::fabs(double(want))),"PWL plus NR output oracle mismatch");double exact=nextIdeal[l]>0?nextIdealNum[received][l]/nextIdeal[l]:0;double abs=std::fabs(double(got)-exact);worstOutputAbs=std::max(worstOutputAbs,abs);double scaled=abs/std::max(1.,std::fabs(exact));worstOutputScaled=std::max(worstOutputScaled,scaled);check(scaled<0.002,"true-exp attention error exceeds 0.2% mixed bound");}
    if(d.out_ready){received++;outputChecks+=16;}
   }
   if(d.value_valid&&d.value_ready){check(valuesSent<valueDim&&d.value_index==valuesSent,"fetched V index");check(!busOutstanding&&busReturned==valueDim*2,"V exposed before full memory fetch");for(unsigned k=0;k<N;k++)check(d.value_bits[k]==valueData[valuesSent][k],"fetched V feature/key packing");valuesSent++;}
   if(!allowFault)check(!d.protocol_error,"capture protocol error");unsigned n=__builtin_popcount(unsigned(d.accepted_add));adds+=n;tileAdds+=n;
  }
  if(heldAW)check(d.aw_valid&&d.aw_address==oldAW&&d.aw_len==oldAWLen,"stalled AW changed");
  if(heldW){check(d.w_valid&&d.w_last==oldWLast&&d.w_strb==0xffffffffu,"stalled W changed");for(unsigned i=0;i<8;i++)check(d.w_data[i]==oldW[i],"stalled W data changed");}
  heldAW=d.aw_valid&&!d.aw_ready;oldAW=d.aw_address;oldAWLen=d.aw_len;
  heldW=d.w_valid&&!d.w_ready;oldWLast=d.w_last;for(unsigned i=0;i<8;i++)oldW[i]=d.w_data[i];
  unsigned wb=std::min({16u,valueDim*2-writtenBeats,unsigned((4096-((outputAddress+uint64_t(writtenBeats)*32)&4095))/32)});
  if(d.aw_valid||d.w_valid)check(lastTile&&received==valueDim,"write before full final output / nonfinal write");
  if(d.aw_valid&&d.aw_ready){check(!awAccepted&&!bPending,"multiple write bursts");check(d.aw_address==outputAddress+uint64_t(writtenBeats)*32&&d.aw_len+1==wb&&d.aw_size==5&&d.aw_burst==1,"write address/burst/page attributes");awAccepted=true;writeBursts++;}
  if(d.w_valid&&d.w_ready){check(burstWritten<wb&&!bPending,"unexpected W beat");check(d.w_last==(burstWritten+1==wb)&&d.w_strb==0xffffffffu,"write strobe/last");if(!awAccepted)wBeforeAW++;
   for(unsigned i=0;i<8;i++){unsigned wi=(writtenBeats+burstWritten)*8+i;float want=val(expectedOut[wi/16][wi%16]);float got=val(d.w_data[i]);check(std::isfinite(got)&&std::fabs(double(got)-want)<=5e-7*std::max(1.,std::fabs(double(want))),"AXI memory data vs independent PWL/NR oracle");outputMemory[wi]=d.w_data[i];writeWords++;}burstWritten++;}
  if(d.b_valid&&d.b_ready){check(awAccepted&&burstWritten==wb,"B before AW/all W");writtenBeats+=wb;burstWritten=0;awAccepted=false;bPending=false;bDelay=0;acceptedB++;writeJobBs++;}
  if(heldAR)check(d.ar_valid&&d.ar_address==heldARAddress&&d.ar_len==heldARLen&&d.ar_size==5&&d.ar_burst==1,"AXI AR changed stalled");heldAR=d.ar_valid&&!d.ar_ready;heldARAddress=d.ar_address;heldARLen=d.ar_len;
  if(d.ar_valid&&d.ar_ready){check(!busOutstanding,"multiple outstanding V bursts");check(d.ar_address==valueAddress+uint64_t(busRequested)*32,"V AXI address");unsigned beats=d.ar_len+1;check(beats==std::min({16u,valueDim*2-busRequested,unsigned((4096-(d.ar_address&4095))/32)}),"V AXI burst/boundary");check(d.ar_size==5&&d.ar_burst==1,"V AXI attributes");burstAddress=d.ar_address;busBeats=beats;busPos=0;busOutstanding=true;busRequested+=beats;axiBursts++;}
  if(d.r_valid&&d.r_ready){check(busOutstanding,"unexpected accepted R");busPos++;busReturned++;axiWords+=8;busPending=false;if(d.r_last)busOutstanding=false;}
  d.clk=1;d.eval();d.clk=0;d.eval();cycle++;
 }
 void reset(){
  // Compute faults do not cancel AXI: drain every issued transaction before reset.
  unsigned quiet=cycle==0?3:0,drain=0;while(quiet<3){d.eval();if(busOutstanding||d.ar_valid||awAccepted||burstWritten||bPending||d.aw_valid||d.w_valid)quiet=0;else quiet++;if(quiet==3)break;step(false);check(++drain<20000,"quiescent reset drain timeout");}
  check(!busOutstanding&&!awAccepted&&!burstWritten&&!bPending,"reset requires quiescent external AXI");writtenBeats=0;writeJobBs=0;heldAW=heldW=false;badWriteResponse=false;bDelay=0;d.b_valid=0;outputAddress=0x3fc0;d.output_address=outputAddress;outputMemory.assign(256,0);valueDim=16;valueAddress=0x1000;d.value_address=valueAddress;valueData.assign(16,{});busRequested=busReturned=0;busPending=false;heldAR=false;badMemoryResponse=false;d.r_valid=0;d.value_dim=16;d.last_tile=1;histNum.clear();histIdealNum.clear();d.fresh=1;histMax={};histDen={};histValid=0;idealDen={};d.begin_valid=0;d.reserve_valid=0;d.cmd_valid=0;d.write_valid=0;set_desc({0,16,0,16,false},16);
  active=false;tile=nullptr;held=false;allowFault=false;holdLast=false;forceResponseBlock=false;responseBlockUntil=0;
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
 void begin(Tile& t,const Desc& p,bool fresh=true,bool last=true,unsigned vd=16,unsigned seed=0){
  desc=p;oracle(t,p);online_oracle(fresh);scoreReceived=0;d.fresh=fresh;
  outputAddress=0x4000-32*(1+(seed%7));d.output_address=last?outputAddress:1;writtenBeats=burstWritten=0;writeJobBs=0;awAccepted=bPending=false;bDelay=0;outputMemory.assign(vd*16,0);
  valueDim=vd;valueAddress=0x2000-32*(1+(seed%7));d.value_address=valueAddress;busRequested=busReturned=0;check(!busOutstanding,"new tile with outstanding AXI");busPending=false;lastTile=last;completionSeen=false;valuesSent=0;weightsReceived=0;numeratorsReceived=0;d.value_dim=vd;d.last_tile=last;
  valueData.assign(vd,{});nextNum.assign(vd,{});nextIdealNum.assign(vd,{});expectedOut.assign(vd,{});
  if(!fresh)check(histNum.size()==vd,"oracle history value dimension");
  for(unsigned f=0;f<vd;f++)for(unsigned k=0;k<N;k++)valueData[f][k]=bits(float(int((f*3+k*7+seed*5)%17)-8));
  for(unsigned f=0;f<vd;f++)for(unsigned l=0;l<N;l++){
   bool old=!fresh&&(histValid&(1u<<l));float num=std::fma(old?val(histNum[f][l]):0.0f,val(alpha[l]),0.0f);
   double exact=old?histIdealNum[f][l]*std::exp(double(val(histMax[l]))-val(nextMax[l])):0;
   for(unsigned k=0;k<N;k++){bool keep=expectedKeep[k]&(1u<<l);num=std::fma(keep?val(weights[k][l]):0.0f,keep?val(valueData[f][k]):0.0f,num);if(keep)exact+=std::exp(double(val(expectedScores[k][l]))-val(nextMax[l]))*val(valueData[f][k]);}
   nextNum[f][l]=bits(num);nextIdealNum[f][l]=exact;expectedOut[f][l]=(nextValid&(1u<<l))?bits(std::fma(num,nr(val(nextDen[l])),0.0f)):0;
  }
  tile=&t;received=0;launched=0;tileAdds=0;firstHold=0;lastHold=0;held=false;
  set_desc(p,t.count*16);d.begin_valid=1;d.eval();check(d.begin_ready,"begin not ready");step();d.begin_valid=0;active=true;
  // Poison every live descriptor field after the accepted begin. Capture slice
  // count, scale and masking must all use the same latched original descriptor.
  set_desc({UINT32_MAX,0,UINT32_MAX,0,!p.causal},7);d.fresh=!fresh;d.value_dim=3;d.last_tile=!last;d.value_address=~valueAddress;d.output_address=~outputAddress;descriptorChecks++;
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
  check(busRequested==0&&!d.ar_valid&&!busOutstanding&&!d.aw_valid&&!d.w_valid,"invalid compute descriptor caused memory side effects");rejectChecks++;reset();
 }
 void reject_context(const Desc& p,unsigned dim,bool noHistory=false){
  if(noHistory)reset();
  d.fresh=0;d.last_tile=uint64_t(p.kb)+16>=p.kv;set_desc(p,dim);d.begin_valid=1;d.eval();check(d.begin_ready,"bad context must be consumed");step(false);
  d.cmd_valid=1;d.reserve_valid=1;d.write_valid=1;
  for(unsigned i=0;i<8;i++){
   d.eval();check(d.protocol_error&&d.busy&&!d.begin_ready&&!d.cmd_ready&&!d.reserve_ready&&!d.write_ready&&!d.out_valid&&!d.tile_done,"bad history context not fail-stop");step(false);
  }
  check(busRequested==0&&!d.ar_valid&&!busOutstanding&&!d.aw_valid&&!d.w_valid,"invalid compute descriptor caused memory side effects");rejectChecks++;reset();
 }
 void finish(){
  // Present actual competing transactions during final output, rather than
  // merely observing readiness with valid low.
  d.begin_valid=1;d.cmd_valid=1;d.cmd_dot=0;d.cmd_addr=0;d.write_valid=1;d.reserve_valid=1;
  unsigned guard=0;while(!completionSeen){step();check(++guard<100000,"attention completion timeout");}
  d.begin_valid=0;d.cmd_valid=0;d.write_valid=0;d.reserve_valid=0;
  check(tileAdds==256*(tile->count-1),"real adder count");check(scoreReceived==16,"scaled probe missing beats");histNum=nextNum;histIdealNum=nextIdealNum;if(lastTile){finalJobs++;successfulWriteJobs++;successfulWriteWords+=valueDim*16;check(writtenBeats==valueDim*2,"final memory incomplete");if(successfulWriteJobs==1){FILE*f=std::fopen("attention-output.bin","wb");check(f,"open memory dump");for(auto u:outputMemory){unsigned char b[4]={uint8_t(u),uint8_t(u>>8),uint8_t(u>>16),uint8_t(u>>24)};std::fwrite(b,1,4,f);}std::fclose(f);f=std::fopen("expected-output.hex","w");check(f,"open oracle dump");for(const auto&r:expectedOut)for(auto u:r)std::fprintf(f,"%08x\n",u);std::fclose(f);f=std::fopen("attention-expected.bin","wb");check(f,"open binary oracle dump");for(const auto&r:expectedOut)for(auto u:r){unsigned char b[4]={uint8_t(u),uint8_t(u>>8),uint8_t(u>>16),uint8_t(u>>24)};std::fwrite(b,1,4,f);}std::fclose(f);}}else check(writtenBeats==0&&!awAccepted&&!burstWritten,"nonfinal memory writes");histMax=nextMax;histDen=nextDen;histValid=nextValid;idealDen=nextIdeal;if(!freshTile)historyTiles++;active=false;tile=nullptr;
  for(unsigned i=0;i<16;i++)step();check(!d.busy,"busy did not release");
 }
};
int main(){
 if(std::fegetround()!=FE_TONEAREST||sizeof(float)!=4)return 1;
 Bench b;b.reset();unsigned tiles=0,slices=0;
 auto run=[&](Tile&t,Desc p,bool fresh,bool last,unsigned vd,unsigned seed){b.preload(t);b.begin(t,p,fresh,last,vd,seed);for(unsigned s=0;s<t.count;s++)b.launch(s);b.finish();tiles++;slices+=t.count;};
 const std::array<Desc,5> cases{{{0,16,0,16,false},{0,16,0,16,true},{7,12,0,9,true},{24,25,0,9,true},{0,0,0,16,false}}};
 for(unsigned count:{1u,4u,8u})for(const Desc&p:cases){Tile t=make_tile(count,11);run(t,p,true,true,count*16,3);}
 {Tile t=make_tile(4,15);run(t,{0,16,0,16,false},true,true,16,2);}
 {Tile t=make_tile(1,13);run(t,{0,16,0,0,true},true,true,16,1);}
 for(unsigned count:{1u,4u,8u})for(bool causal:{false,true}){
  unsigned length=count==1&&!causal?64:3;
  for(unsigned k=0;k<length;k++){
   Tile stream=make_tile(count,41+k),q=make_tile(count,41);
   for(unsigned s=0;s<count;s++){
    for(unsigned l=0;l<N;l++)for(unsigned r=0;r<N;r++)stream.slices[s].q[l][r]=q.slices[s].q[l][r];
    for(unsigned l=0;l<N;l++)for(unsigned j=0;j<N;j++){float v=0;for(int r=N-1;r>=0;r--)v=std::fma(stream.slices[s].q[l][r],stream.slices[s].k[j][r],v);stream.slices[s].partial[l][j]=bits(v);stream.sums[l][j]=s==0?v:std::fma(stream.sums[l][j],1.0f,v);}
   }
   run(stream,{causal?24u:0u,causal?25u:13u,k*16,length*16-3,causal},k==0,k+1==length,count*16,k);
  }
 }
 b.check(b.doneChecks==tiles,"one completion per key tile");
 b.reject({0,16,0,16,false},32);b.reject({8,7,0,16,false},16);b.reject_context({0,16,0,64,false},16,true);
 b.check(b.rawChecks==256*slices&&b.alignedChecks==256*slices,"mesh token counts");b.check(b.readChecks==32*slices&&b.dataChecks==512*slices&&b.peChecks==512*slices,"real SRAM/controller counts");
 b.check(b.scoreChecks==256*tiles&&b.weightChecks==256*tiles,"all scores and weights");
 // A bad V is rejected after online state has progressed: the aggregate must
 // latch fault and refuse every continuation until global reset.
 {Tile t=make_tile(1,11);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.valueData[0][15]=0x7fc00000u;b.allowFault=true;b.launch(0);unsigned guard=0;while(!b.d.protocol_error){b.step();b.check(++guard<10000,"bad V fault timeout");}b.d.begin_valid=1;b.d.fresh=0;b.d.cmd_valid=1;b.d.write_valid=1;b.d.reserve_valid=1;for(unsigned c=0;c<8;c++){b.d.eval();b.check(b.d.protocol_error&&b.d.busy&&!b.d.begin_ready&&!b.d.cmd_ready&&!b.d.write_ready&&!b.d.reserve_ready&&!b.d.out_valid,"PV error allowed continuation");b.step(false);}b.rejectChecks++;b.reset();run(t,{0,16,0,16,false},true,true,16,4);}
 // Reset an in-flight mesh/online transaction and flush unreset mesh links.
 {Tile t=make_tile(1,12);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.launch(0);b.check(!b.completionSeen,"reset fixture already complete");while(b.busOutstanding||b.busReturned<b.valueDim*2)b.step();b.reset();run(t,{0,16,0,16,false},true,true,16,5);}
 // Aggregate descriptor guards, each independent of malformed PE work.
 auto rejectTop=[&](Desc p,unsigned vd,bool fresh,bool last){b.valueDim=vd;b.valueAddress=0x1000;b.d.value_address=b.valueAddress;b.valueData.assign(vd,{});b.busRequested=b.busReturned=0;b.d.fresh=fresh;b.set_desc(p,16);b.d.value_dim=vd;b.d.last_tile=last;b.d.begin_valid=1;b.d.eval();b.check(b.d.begin_ready,"bad top descriptor not consumed");b.step(false);b.d.cmd_valid=1;b.d.write_valid=1;b.d.reserve_valid=1;for(unsigned c=0;c<8;c++){b.d.eval();b.check(b.d.protocol_error&&b.d.busy&&!b.d.begin_ready&&!b.d.cmd_ready&&!b.d.write_ready&&!b.d.reserve_ready&&!b.d.out_valid,"top descriptor did not fail-stop");b.step(false);}b.check(b.busRequested==0&&!b.d.ar_valid&&!b.busOutstanding&&!b.d.aw_valid&&!b.d.w_valid,"invalid top descriptor caused memory side effects");b.rejectChecks++;b.reset();};
 b.reset();rejectTop({0,16,16,32,false},16,true,true); // missing key prefix
 rejectTop({0,16,0,32,false},16,true,true); // premature last marker
 rejectTop({0,16,0,16,false},16,true,false); // omitted last marker
 {Tile t=make_tile(1,11);run(t,{0,16,0,16,false},true,true,16,2);rejectTop({0,16,0,16,false},16,false,true);}
 {Tile t=make_tile(1,11);run(t,{0,16,0,32,false},true,false,16,2);rejectTop({0,16,16,32,false},64,false,true);}
 // Reset with the last normalized feature stalled: task remains owned and no
 // completion may pulse. The next fresh full attention must recover cleanly.
 {Tile t=make_tile(1,12);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.holdLast=true;b.launch(0);unsigned guard=0;while(!(b.d.out_valid&&b.d.out_index==15)){b.step();b.check(++guard<10000,"last-output reset timeout");}for(unsigned c=0;c<8;c++){b.step();b.check(b.d.busy&&!b.d.begin_ready&&!b.d.write_ready&&!b.d.tile_done,"last stall released task");}b.reset();run(t,{0,16,0,16,false},true,true,16,5);}
 // AXI RRESP failure must be drained and then reject any continuation.
 {Tile t=make_tile(1,12);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.badMemoryResponse=true;b.allowFault=true;unsigned guard=0;while(!b.d.protocol_error||b.busOutstanding){b.step(false);b.check(++guard<10000,"memory fault drain timeout");}b.check(!b.d.out_valid&&!b.d.begin_ready&&!b.d.write_ready,"memory error reopened wrapper");b.rejectChecks++;b.reset();run(t,{0,16,0,16,false},true,true,16,4);}
 // Invalid final destinations must fail before compute or any bus request.
 for(uint64_t addr:{uint64_t(1),UINT64_MAX-31}){b.reset();b.d.output_address=addr;b.set_desc({0,16,0,16,false},16);b.d.value_dim=16;b.d.last_tile=1;b.d.fresh=1;b.d.begin_valid=1;b.d.eval();b.check(b.d.begin_ready,"bad output descriptor not consumed");b.step(false);b.d.cmd_valid=b.d.reserve_valid=b.d.write_valid=1;for(unsigned i=0;i<12;i++){b.d.eval();b.check(b.d.protocol_error&&!b.d.cmd_ready&&!b.d.reserve_ready&&!b.d.write_ready&&!b.d.begin_ready&&!b.d.ar_valid&&!b.d.aw_valid&&!b.d.w_valid&&!b.d.tile_done,"invalid output address not rejected before side effects");b.step(false);}b.rejectChecks++;b.reset();}
 // Invalid V address faults independently of output-address validation.
 for(uint64_t addr:{uint64_t(1),UINT64_MAX-31}){b.reset();b.d.value_address=addr;b.d.begin_valid=1;b.d.eval();b.check(b.d.begin_ready,"bad V descriptor not consumed");b.step(false);b.d.begin_valid=0;for(unsigned i=0;i<12;i++)b.step(false);b.d.cmd_valid=b.d.reserve_valid=1;b.d.eval();b.check(b.d.protocol_error&&!b.d.cmd_ready&&!b.d.reserve_ready&&!b.d.ar_valid&&!b.d.aw_valid&&!b.d.w_valid&&!b.d.tile_done&&b.writtenBeats==0&&b.busRequested==0,"invalid V address caused side effects");b.rejectChecks++;b.reset();}
 // B failure occurs after memory side effects: quarantine the entire job, no
 // completion or new bursts, drain before reset and prove recovery.
 for(unsigned failAt:{0u,1u,2u}){Tile t=make_tile(1,13);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.badWriteResponse=true;b.failBAt=failAt;b.allowFault=true;b.launch(0);unsigned guard=0;while(!b.d.protocol_error){b.step();b.check(++guard<10000,"B error timeout");}b.check(!b.completionSeen&&b.writtenBeats>0&&b.writtenBeats<=b.valueDim*2,"B error fixture must have memory side effects");b.check((failAt==2)==(b.writtenBeats==b.valueDim*2),"last-B fault coverage mismatch");for(unsigned i=0;i<20;i++){b.d.eval();b.check(b.d.busy&&!b.d.tile_done&&!b.d.begin_ready&&!b.d.aw_valid&&!b.d.w_valid,"B error resumed or completed");b.step(false);}b.rejectChecks++;b.reset();run(t,{0,16,0,16,false},true,true,16,5);}
 // Reset request while an accepted write awaits response: model helper drains
 // every AXI beat/response before asserting reset; no local cancellation.
 {Tile t=make_tile(1,14);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.launch(0);unsigned guard=0;while(!(b.awAccepted&&b.burstWritten>0)){b.step();b.check(++guard<10000,"pending-write reset fixture timeout");}b.check(!b.completionSeen,"write response prematurely completed");b.reset();run(t,{0,16,0,16,false},true,true,16,6);}
 b.check(b.wBeforeAW>0,"W-before-AW coverage missing");
 std::printf("WRITEBACK: bursts=%u words=%u B=%u W-before-AW=%u successful_jobs=%u successful_words=%u\n",b.writeBursts,b.writeWords,b.acceptedB,b.wBeforeAW,b.successfulWriteJobs,b.successfulWriteWords);
 std::printf("MEMORY: AXI256 bursts=%u words=%u\n",b.axiBursts,b.axiWords);
 std::printf("PASS: memory-writeback integrated attention tiles=%u jobs=%u values=%u finalwords=%u weights=%u raw=%u SRAM=%u rejects=%u stalls=%u cycles=%u true_exp_mixed_error=%.9g abs=%.9g; actual controller/SRAM/PE, FP32 sliced dots/PWL64/PV/NR, d16/64/128, fixed-Q64keytiles, causal/unequal/padding/emptyrows\n",tiles,b.finalJobs,b.numeratorChecks,b.outputChecks,b.weightChecks,b.rawChecks,b.dataChecks,b.rejectChecks,b.outputStalls,b.cycle,b.worstOutputScaled,b.worstOutputAbs);
}
