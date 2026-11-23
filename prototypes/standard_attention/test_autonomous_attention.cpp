#include "Vautonomous_attention.h"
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
 uint64_t qkAddress=0x10000-32*3,qkBurstAddress=0,oldQKAddress=0;
 std::vector<uint16_t> qkData;bool qkOutstanding=false,qkPending=false,heldQK=false,badQKResponse=false;
 bool adjacent=false;unsigned tileWrites=0;bool innerBegun=false;unsigned qkRequested=0,qkReturned=0,qkBeats=0,qkPos=0,oldQKLen=0,qkBursts=0,qkWords=0,job=0;
 Vautonomous_attention d;std::mt19937 rng{19607};unsigned cycle=0;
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
  d.qk_ar_ready=rng()%3!=0;
  if(qkOutstanding&&!qkPending&&rng()%4!=0)qkPending=true;
  d.qk_r_valid=qkPending;d.qk_r_last=qkPos+1==qkBeats;d.qk_r_resp=badQKResponse&&qkReturned==0?2:0;
  for(unsigned w=0;w<8;w++){unsigned i=unsigned((qkBurstAddress-qkAddress)/2)+qkPos*16+w*2;d.qk_r_data[w]=i+1<qkData.size()?uint32_t(qkData[i])|(uint32_t(qkData[i+1])<<16):0;}
  d.ar_ready=rng()%3!=0;if(busOutstanding&&!busPending&&rng()%4!=0)busPending=true;
  d.r_valid=busPending;d.r_last=busPos+1==busBeats;d.r_resp=badMemoryResponse&&busReturned==0?2:0;
  for(unsigned w=0;w<8;w++){unsigned wi=unsigned((burstAddress-valueAddress)/4)+busPos*8+w;d.r_data[w]=wi<valueData.size()*16?valueData[wi/16][wi%16]:0;}
  d.aw_ready=(rng()%4==0);d.w_ready=(rng()%3!=0);
  if(awAccepted&&burstWritten==std::min({16u,valueDim*2-writtenBeats,unsigned((4096-((outputAddress+uint64_t(writtenBeats)*32)&4095))/32)})&&!bPending){if(++bDelay>=9)bPending=true;}
  d.b_valid=bPending;d.b_resp=badWriteResponse&&writeJobBs==failBAt?2:0;
  d.out_ready=inspect&&((rng()%3)!=0);d.clk=0;d.eval();
  if(inspect){
   if(d.write_valid&&d.write_ready){check(qkReturned*16==qkData.size()&&!qkOutstanding,"scratchpad before full QK validation");check(d.write_addr<qkData.size()/16,"scratchpad address range");for(unsigned r=0;r<N;r++)check(d.write_data[r]==memory[d.write_addr][r],"QK memory-to-SRAM data");writes++;tileWrites++;}
   if(d.begin_valid&&d.begin_ready){check(tileWrites==qkData.size()/16&&!qkOutstanding,"inner begin before QK preload done");innerBegun=true;}
   if(d.cmd_valid&&d.cmd_ready)observe_command(d.cmd_dot,d.cmd_addr);

   if(d.tile_done){check(d.done_job_id==job,"done job id not latched");check(!lastTile || (writtenBeats==valueDim*2&&!awAccepted&&!bPending&&!badWriteResponse),"tile_done before final successful B");check(received==(lastTile?valueDim:0)&&numeratorsReceived==valueDim,"tile_done before final result consumed");doneChecks++;completionSeen=true;d.desc_valid=0;d.eval();}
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
   if(active&&!completionSeen){check(d.busy&&!d.desc_ready,"task ownership released early");}
   if(d.score_valid){check(scoreReceived<N&&d.score_index==scoreReceived,"scaled probe index");check(d.score_keep==expectedKeep[scoreReceived]&&d.tile_max_valid==expectedMaxValid,"scaled probe mask/max");for(unsigned l=0;l<N;l++){if(d.score_bits[l]!=expectedScores[scoreReceived][l])fail("scaled score",l,scoreReceived,d.score_bits[l],expectedScores[scoreReceived][l]);if(d.tile_max_bits[l]!=expectedMax[l])fail("scaled maximum",l,scoreReceived,d.tile_max_bits[l],expectedMax[l]);}if(d.score_ready){scoreChecks+=16;scoreReceived++;}}
   if(d.weight_valid){check(weightsReceived<16&&d.weight_index==weightsReceived,"weight order");check(d.weight_keep==expectedKeep[weightsReceived]&&d.max_valid==nextValid,"online keep/valid");for(unsigned l=0;l<N;l++){check(d.alpha_bits[l]==alpha[l]&&d.denominator_bits[l]==nextDen[l],"online state");check(d.weight_bits[l]==weights[weightsReceived][l],"PWL weight");}if(d.weight_ready){weightsReceived++;weightChecks+=16;}}
   if(d.numerator_valid){check(numeratorsReceived<valueDim&&d.numerator_index==numeratorsReceived,"numerator order");for(unsigned l=0;l<N;l++)if(d.numerator_bits[l]!=nextNum[numeratorsReceived][l])fail("PV recurrence",l,numeratorsReceived,d.numerator_bits[l],nextNum[numeratorsReceived][l]);if(d.numerator_ready){numeratorsReceived++;numeratorChecks+=16;}}
   if(d.out_valid){check(lastTile,"non-final key tile leaked attention output");check(received<valueDim&&d.out_index==received,"attention output order");check(!d.cmd_ready&&!d.desc_ready,"output pending admitted competing work");finalizerBlockedChecks++;
    for(unsigned l=0;l<N;l++){float got=val(d.out_bits[l]),want=val(expectedOut[received][l]);check(std::isfinite(got),"nonfinite final output");double err=std::fabs(double(got)-want);check(err<=5e-7*std::max(1.,std::fabs(double(want))),"PWL plus NR output oracle mismatch");double exact=nextIdeal[l]>0?nextIdealNum[received][l]/nextIdeal[l]:0;double abs=std::fabs(double(got)-exact);worstOutputAbs=std::max(worstOutputAbs,abs);double scaled=abs/std::max(1.,std::fabs(exact));worstOutputScaled=std::max(worstOutputScaled,scaled);check(scaled<0.002,"true-exp attention error exceeds 0.2% mixed bound");}
    if(d.out_ready){received++;outputChecks+=16;}
   }
   if(d.value_valid&&d.value_ready){check(valuesSent<valueDim&&d.value_index==valuesSent,"fetched V index");check(!busOutstanding&&busReturned==valueDim*2,"V exposed before full memory fetch");for(unsigned k=0;k<N;k++)check(d.value_bits[k]==valueData[valuesSent][k],"fetched V feature/key packing");valuesSent++;}
   if(!allowFault)check(!d.protocol_error,"capture protocol error");unsigned n=__builtin_popcount(unsigned(d.accepted_add));adds+=n;tileAdds+=n;
  }
  if(heldQK)check(d.qk_ar_valid&&d.qk_ar_address==oldQKAddress&&d.qk_ar_len==oldQKLen,"QK AR changed stalled");
  heldQK=d.qk_ar_valid&&!d.qk_ar_ready;oldQKAddress=d.qk_ar_address;oldQKLen=d.qk_ar_len;
  if(d.qk_ar_valid&&d.qk_ar_ready){check(!qkOutstanding,"QK multiple outstanding");check(d.qk_ar_address==qkAddress+uint64_t(qkRequested)*32,"QK address");unsigned n=d.qk_ar_len+1;check(n==std::min({16u,unsigned(qkData.size()/16)-qkRequested,unsigned((4096-(d.qk_ar_address&4095))/32)}),"QK page/burst");check(d.qk_ar_size==5&&d.qk_ar_burst==1,"QK attrs");qkBurstAddress=d.qk_ar_address;qkBeats=n;qkPos=0;qkOutstanding=true;qkRequested+=n;qkBursts++;}
  if(d.qk_r_valid&&d.qk_r_ready){check(qkOutstanding,"QK unexpected R");qkPos++;qkReturned++;qkWords+=16;qkPending=false;if(d.qk_r_last)qkOutstanding=false;}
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
  if(d.ar_valid&&d.ar_ready){check(innerBegun&&tileWrites==qkData.size()/16,"V fetch before QK compute begin");check(!busOutstanding,"multiple outstanding V bursts");check(d.ar_address==valueAddress+uint64_t(busRequested)*32,"V AXI address");unsigned beats=d.ar_len+1;check(beats==std::min({16u,valueDim*2-busRequested,unsigned((4096-(d.ar_address&4095))/32)}),"V AXI burst/boundary");check(d.ar_size==5&&d.ar_burst==1,"V AXI attributes");burstAddress=d.ar_address;busBeats=beats;busPos=0;busOutstanding=true;busRequested+=beats;axiBursts++;}
  if(d.r_valid&&d.r_ready){check(busOutstanding,"unexpected accepted R");busPos++;busReturned++;axiWords+=8;busPending=false;if(d.r_last)busOutstanding=false;}
  d.clk=1;d.eval();
  // The memory model retires each accepted beat at this rising edge. Withdraw
  // its VALID before evaluating post-edge combinational diagnostics: otherwise
  // the old last beat appears as a new response after the router frees its RID.
  // Pending (not accepted) beats keep VALID and their payload stable.
  d.qk_r_valid=qkPending;d.r_valid=busPending;d.b_valid=bPending;
  d.clk=0;d.eval();cycle++;
 }
 void reset(){
  // Compute faults do not cancel AXI: drain every issued transaction before reset.
  unsigned quiet=cycle==0?3:0,drain=0;while(quiet<3){d.eval();if(qkOutstanding||d.qk_ar_valid||busOutstanding||d.ar_valid||awAccepted||burstWritten||bPending||d.aw_valid||d.w_valid)quiet=0;else quiet++;if(quiet==3)break;step(false);check(++drain<20000,"quiescent reset drain timeout");}
  check(!qkOutstanding&&!busOutstanding&&!awAccepted&&!burstWritten&&!bPending,"reset requires quiescent external AXI");writtenBeats=0;writeJobBs=0;heldAW=heldW=false;badWriteResponse=false;bDelay=0;d.b_valid=0;outputAddress=0x3fc0;d.output_address=outputAddress;outputMemory.assign(256,0);valueDim=16;valueAddress=0x1000;d.value_address=valueAddress;valueData.assign(16,{});busRequested=busReturned=0;busPending=false;heldAR=false;badMemoryResponse=false;d.r_valid=0;d.value_dim=16;d.last_tile=1;histNum.clear();histIdealNum.clear();d.fresh=1;histMax={};histDen={};histValid=0;idealDen={};d.desc_valid=0;set_desc({0,16,0,16,false},16);
  tileWrites=0;innerBegun=false;qkRequested=qkReturned=0;qkPending=false;heldQK=false;badQKResponse=false;d.qk_r_valid=0;d.qk_address=qkAddress;d.memory_base=0;d.memory_limit=0x100000;d.q_identity=7;d.context_id=9;d.job_id=0;active=false;tile=nullptr;held=false;allowFault=false;holdLast=false;forceResponseBlock=false;responseBlockUntil=0;
  reads.clear();pes.clear();raws.clear();aligned.clear();d.flush=1;d.reset=1;
  for(unsigned i=0;i<4;i++)step(false);d.reset=0;
  for(unsigned i=0;i<6*N;i++)step(false);
  d.flush=0;d.eval();check(!d.protocol_error&&!d.out_valid&&!d.busy,"reset flush");
 }
 void preload(Tile& t){
  check(!d.busy,"preload busy");qkData.clear();
  for(unsigned s=0;s<t.count;s++)for(unsigned kind=0;kind<2;kind++)for(unsigned j=0;j<N;j++){
   unsigned addr=s*32+kind*16+j;
   for(unsigned r=0;r<N;r++){memory[addr][r]=half(kind?t.slices[s].k[j][r]:t.slices[s].q[N-1-j][r]);qkData.push_back(memory[addr][r]);}
  }
  tileWrites=0;innerBegun=false;qkRequested=qkReturned=0;qkPending=false;check(!qkOutstanding,"preload outstanding");
 }
 void begin(Tile& t,const Desc& p,bool fresh=true,bool last=true,unsigned vd=16,unsigned seed=0){
  desc=p;oracle(t,p);online_oracle(fresh);scoreReceived=0;d.fresh=fresh;
  outputAddress=adjacent?qkAddress+uint64_t(t.count*16+vd)*64:0x30000-32*(1+(seed%7));d.output_address=last?outputAddress:1;writtenBeats=burstWritten=0;writeJobBs=0;awAccepted=bPending=false;bDelay=0;outputMemory.assign(vd*16,0);
  valueDim=vd;valueAddress=adjacent?qkAddress+uint64_t(t.count)*1024:0x20000-32*(1+(seed%7));d.value_address=valueAddress;busRequested=busReturned=0;check(!busOutstanding,"new tile with outstanding AXI");busPending=false;lastTile=last;completionSeen=false;valuesSent=0;weightsReceived=0;numeratorsReceived=0;d.value_dim=vd;d.last_tile=last;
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
  set_desc(p,t.count*16);d.qk_address=qkAddress;d.memory_base=adjacent?qkAddress:0;d.memory_limit=adjacent?outputAddress+uint64_t(vd)*64:0x100000;d.q_identity=7;d.context_id=9;d.job_id=++job;d.desc_valid=1;d.eval();check(d.desc_ready,"begin not ready");step();d.desc_valid=0;active=true;
  // Poison every live descriptor field after the accepted begin. Capture slice
  // count, scale and masking must all use the same latched original descriptor.
  set_desc({UINT32_MAX,0,UINT32_MAX,0,!p.causal},7);d.fresh=!fresh;d.value_dim=3;d.last_tile=!last;d.value_address=~valueAddress;d.output_address=~outputAddress;d.qk_address=~qkAddress;d.memory_base=UINT64_MAX;d.memory_limit=0;d.q_identity=88;d.context_id=99;d.job_id=777;descriptorChecks++;

 }
 void observe_command(bool dot,unsigned addr){
  unsigned index=addr/32;
  check(tile&&index<tile->count,"autonomous command slice range");
  check(addr==index*32+(dot?16:0),"autonomous command address");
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
  if(dot)launched++;commands++;
 }
 void launch(unsigned index){
  unsigned guard=0;while(launched<=index){step();check(++guard<100000,"autonomous launch timeout");}
 }
 void finish(){
  // Present actual competing transactions during final output, rather than
  // merely observing readiness with valid low.
  d.desc_valid=1;
  unsigned guard=0;while(!completionSeen){step();check(++guard<100000,"attention completion timeout");}
  d.desc_valid=0;
  check(tileAdds==256*(tile->count-1),"real adder count");check(scoreReceived==16,"scaled probe missing beats");histNum=nextNum;histIdealNum=nextIdealNum;if(lastTile){finalJobs++;successfulWriteJobs++;successfulWriteWords+=valueDim*16;check(writtenBeats==valueDim*2,"final memory incomplete");if(successfulWriteJobs==1){FILE*f=std::fopen("attention-output.bin","wb");check(f,"open memory dump");for(auto u:outputMemory){unsigned char b[4]={uint8_t(u),uint8_t(u>>8),uint8_t(u>>16),uint8_t(u>>24)};std::fwrite(b,1,4,f);}std::fclose(f);f=std::fopen("expected-output.hex","w");check(f,"open oracle dump");for(const auto&r:expectedOut)for(auto u:r)std::fprintf(f,"%08x\n",u);std::fclose(f);f=std::fopen("attention-expected.bin","wb");check(f,"open binary oracle dump");for(const auto&r:expectedOut)for(auto u:r){unsigned char b[4]={uint8_t(u),uint8_t(u>>8),uint8_t(u>>16),uint8_t(u>>24)};std::fwrite(b,1,4,f);}std::fclose(f);}}else check(writtenBeats==0&&!awAccepted&&!burstWritten,"nonfinal memory writes");histMax=nextMax;histDen=nextDen;histValid=nextValid;idealDen=nextIdeal;if(!freshTile)historyTiles++;active=false;tile=nullptr;
  for(unsigned i=0;i<16;i++)step();check(!d.busy,"busy did not release");
 }
};
int main(){
 if(std::fegetround()!=FE_TONEAREST||sizeof(float)!=4)return 1;
 Bench b;b.reset();unsigned tiles=0,slices=0;
 auto run=[&](Tile&t,Desc p,bool fresh,bool last,unsigned vd,unsigned seed){b.preload(t);b.begin(t,p,fresh,last,vd,seed);b.finish();tiles++;slices+=t.count;};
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
 {Tile t=make_tile(8,12);b.adjacent=true;run(t,{0,16,0,16,false},true,true,128,1);b.adjacent=false;}
 b.check(b.doneChecks==tiles,"one completion per tile");
 b.check(b.rawChecks==256*slices&&b.alignedChecks==256*slices,"mesh token counts");
 b.check(b.readChecks==32*slices&&b.dataChecks==512*slices&&b.peChecks==512*slices,"SRAM/controller counts");
 b.check(b.writes==32*slices,"loaded SRAM row count");
 b.check(b.scoreChecks==256*tiles&&b.weightChecks==256*tiles,"scores weights");
 auto defaults=[&](){b.set_desc({0,16,0,16,false},16);b.d.fresh=1;b.d.last_tile=1;b.d.value_dim=16;b.d.qk_address=b.qkAddress;b.d.value_address=0x20000;b.d.output_address=0x30000;b.d.memory_base=0;b.d.memory_limit=0x100000;b.d.q_identity=7;b.d.context_id=9;b.d.job_id=91;};
 auto reject=[&](){unsigned qr=b.qkRequested,vr=b.busRequested,wr=b.writeBursts;b.d.desc_valid=1;b.d.eval();b.check(b.d.desc_ready,"reject not accepted");b.step(false);b.d.desc_valid=0;for(unsigned i=0;i<20;i++){b.step(false);b.check(b.d.protocol_error&&b.d.busy&&!b.d.desc_ready&&!b.d.tile_done&&!b.d.begin_valid&&!b.d.qk_ar_valid&&!b.d.ar_valid&&!b.d.aw_valid&&!b.d.w_valid,"invalid descriptor side effect/fault");}b.check(qr==b.qkRequested&&vr==b.busRequested&&wr==b.writeBursts,"invalid descriptor emitted AXI");b.rejectChecks++;b.reset();};
 for(unsigned kind=0;kind<20;kind++){
  b.reset();defaults();
  switch(kind){
   case 0:b.d.head_dim=32;break;case 1:b.d.value_dim=32;break;
   case 2:b.d.query_base=8;b.d.query_end=7;break;
   case 3:b.d.query_base=0xfffffff1u;b.d.query_end=0xffffffffu;break;
   case 4:b.d.key_base=0xfffffff1u;b.d.kv_length=0xffffffffu;break;
   case 5:b.d.key_base=16;b.d.kv_length=32;break;
   case 6:b.d.kv_length=32;break;case 7:b.d.last_tile=0;break;
   case 8:b.d.fresh=0;break;
   case 9:b.d.qk_address=1;break;case 10:b.d.value_address=1;break;case 11:b.d.output_address=1;break;
   case 12:b.d.qk_address=UINT64_MAX-31;break;case 13:b.d.value_address=UINT64_MAX-31;break;case 14:b.d.output_address=UINT64_MAX-31;break;
   case 15:b.d.output_address=b.qkAddress;break;case 16:b.d.output_address=0x20000;break;
   case 17:b.d.memory_base=b.qkAddress+32;break;case 18:b.d.memory_limit=0x30000+1023;break;
   case 19:b.d.memory_base=b.d.memory_limit;break;
  }reject();
 }
 // Context metadata is checked before fetching even if the numerical metadata
 // remains otherwise valid. Caller controls immutable Q identity, not a hash.
 for(unsigned kind=0;kind<6;kind++){
  Tile t=make_tile(1,21);run(t,{0,16,0,32,false},true,false,16,2);defaults();b.d.fresh=0;b.d.key_base=16;b.d.kv_length=32;
  if(kind==0)b.d.context_id=10;if(kind==1)b.d.q_identity=8;if(kind==2)b.d.query_end=15;if(kind==3)b.d.head_dim=64;if(kind==4){b.d.key_base=0;b.d.last_tile=0;}if(kind==5)b.d.causal=1;reject();
 }
 {Tile t=make_tile(1,21);run(t,{0,16,0,16,false},true,true,16,2);defaults();b.d.fresh=0;reject();}
 // Failed QK transport never begins computation or the V reader; reset is
 // applied only after the accepted read transaction has drained.
 {Tile t=make_tile(1,12);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.badQKResponse=true;b.allowFault=true;unsigned guard=0;while(!b.d.protocol_error||b.qkOutstanding){b.step(false);b.check(++guard<10000,"QK fault drain timeout");}b.check(!b.d.begin_valid&&b.busRequested==0&&b.writtenBeats==0&&!b.d.tile_done,"QK fault started compute/V/write");b.rejectChecks++;b.reset();run(t,{0,16,0,16,false},true,true,16,4);}
 // Accepted reads must be completed before reset even during QK preload.
 {Tile t=make_tile(1,12);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);while(!b.qkOutstanding)b.step();b.reset();run(t,{0,16,0,16,false},true,true,16,5);}
 // Quarantine errors after partial output memory mutation, including last B.
 for(unsigned failAt:{0u,1u,2u}){Tile t=make_tile(1,13);b.preload(t);b.begin(t,{0,16,0,16,false},true,true,16,3);b.badWriteResponse=true;b.failBAt=failAt;b.allowFault=true;unsigned guard=0;while(!b.d.protocol_error){b.step();b.check(++guard<10000,"B error timeout");}b.check(!b.completionSeen&&b.writtenBeats>0&&b.writtenBeats<=b.valueDim*2,"B fault side effect fixture");b.check((failAt==2)==(b.writtenBeats==b.valueDim*2),"last-B coverage");for(unsigned i=0;i<20;i++){b.d.eval();b.check(b.d.busy&&!b.d.tile_done&&!b.d.desc_ready&&!b.d.aw_valid&&!b.d.w_valid,"B fault resumed");b.step(false);}b.rejectChecks++;b.reset();run(t,{0,16,0,16,false},true,true,16,5);}
 b.check(b.wBeforeAW>0,"W-before-AW missing");
 std::printf("WRITEBACK: bursts=%u words=%u B=%u W-before-AW=%u successful_jobs=%u successful_words=%u\n",b.writeBursts,b.writeWords,b.acceptedB,b.wBeforeAW,b.successfulWriteJobs,b.successfulWriteWords);
 std::printf("MEMORY: QK bursts=%u FP16words=%u V bursts=%u FP32words=%u\n",b.qkBursts,b.qkWords,b.axiBursts,b.axiWords);
 std::printf("PASS: autonomous attention tiles=%u jobs=%u values=%u finalwords=%u weights=%u raw=%u SRAM=%u rejects=%u stalls=%u cycles=%u true_exp_mixed_error=%.9g abs=%.9g\n",tiles,b.finalJobs,b.numeratorChecks,b.outputChecks,b.weightChecks,b.rawChecks,b.dataChecks,b.rejectChecks,b.outputStalls,b.cycle,b.worstOutputScaled,b.worstOutputAbs);
}
