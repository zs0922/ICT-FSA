#ifdef FSA_NM37_MEMORY_PATH
#include "Vnm37_memory_attention.h"
using Vaxi_control_attention = Vnm37_memory_attention;
#else
#include "Vaxi_control_attention.h"
#endif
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
#ifdef FSA_CAPTURED_QKV
std::vector<float> capturedV;
#endif
#ifdef FSA_NM37_FULL_PATH
constexpr uint64_t high_control_offset=0x10000000ULL; // Representable by Lite32.
#else
constexpr uint64_t high_control_offset=0x100000000ULL;
#endif
unsigned control_id(unsigned count){
#ifdef FSA_NM37_FULL_PATH
 return 0; // Actual XDMA AXI-Lite ingress has no transaction-ID field.
#else
 return count%16;
#endif
}
#ifdef FSA_NM37_READ_CONTENTION
unsigned totalXDReads=0,totalReadOverlap=0;
#endif
#ifdef FSA_NM37_WRITE_CONTENTION
unsigned totalXDWrites=0,totalWriteOverlap=0;
#endif
#ifdef FSA_NM37_STARTUP_PATH
unsigned apbTick=0,startupChecks=0;
#endif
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
#include <map>
struct Bench {
 Vaxi_control_attention d;std::mt19937 rng{23091};unsigned cycle=0,jobs=0,tiles=0,writes=0,reads=0,rejects=0,job=0;
 std::map<uint64_t,uint32_t> mem;
 uint64_t qkAddress=0x10000-96,valueAddress=0x20000-96,outputAddress=0x30000-128;
 struct Burst{bool active=false;uint64_t address=0;unsigned beats=0,pos=0;};std::array<Burst,2> rb{};
 bool pendingR=false;unsigned pendingID=0;bool awSeen=false,pendingB=false;unsigned burstW=0,doneW=0,bdelay=0,jobBs=0;
 unsigned arCount=0,rCount=0,awCount=0,wCount=0,bCount=0,wBeforeAW=0,badBAt=0;bool badB=false,badID=false;
 bool heldAR=false,heldAW=false,heldW=false;uint64_t oldAR=0,oldAW=0;unsigned oldARLen=0,oldARID=0,oldAWLen=0;std::array<uint32_t,8> oldW{};bool oldWLast=false;
 bool lastTile=true;unsigned valueDim=16;std::vector<Row> valueData,histNum,nextNum,expectedOut;std::vector<std::array<double,N>> histIdealNum,nextIdealNum;
 bool freshTile=true;double worstOutputAbs=0,worstOutputScaled=0,worstExp=0,worstDen=0;
 std::array<uint32_t,N> histMax{},histDen{},nextMax{},nextDen{},alpha{};std::array<double,N> idealDen{},nextIdeal{};
 std::array<std::array<uint32_t,N>,N> weights{},expectedScores{};std::array<uint16_t,N> expectedKeep{};std::array<uint32_t,N> expectedMax{};uint16_t histValid=0,nextValid=0,expectedMaxValid=0;
 void check(bool x,const char*s){if(!x){std::fprintf(stderr,"FAIL MMIO attention %s cycle=%u job=%u\n",s,cycle,job);std::exit(1);}}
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
 void eval(){d.clk=0;d.eval();}
 unsigned writeBurst(){return std::min({16u,valueDim*2-doneW,unsigned((4096-((outputAddress+uint64_t(doneW)*32)&4095))/32)});}
 void step(){
  d.ar_ready=rng()%3!=0;d.aw_ready=rng()%4==0;d.w_ready=rng()%3!=0;
  if(!pendingR){unsigned id=rng()%2;if(rb[id].active&&rng()%4!=0){pendingR=true;pendingID=id;}}
  d.r_valid=pendingR;d.r_id=pendingID;d.r_resp=0;auto&r=rb[pendingID];d.r_last=r.pos+1==r.beats;
  for(unsigned w=0;w<8;w++){d.r_data[w]=0;if(pendingR){auto it=mem.find(r.address+uint64_t(r.pos)*32+w*4);check(it!=mem.end(),"response outside packed input");d.r_data[w]=it->second;}}
  if(awSeen&&burstW==writeBurst()&&!pendingB&&++bdelay>=7)pendingB=true;
  d.b_id=badID&&jobBs==badBAt?1:0;d.b_valid=pendingB;d.b_resp=badB&&jobBs==badBAt?2:0;eval();
  if(heldAR)check(d.ar_valid&&d.ar_address==oldAR&&d.ar_len==oldARLen&&d.ar_id==oldARID,"held AR changed");
  if(heldAW)check(d.aw_valid&&d.aw_address==oldAW&&d.aw_len==oldAWLen,"held AW changed");
  if(heldW){check(d.w_valid&&d.w_last==oldWLast&&d.w_strb==0xffffffffu,"held W metadata");for(unsigned i=0;i<8;i++)check(d.w_data[i]==oldW[i],"held W data");}
  heldAR=d.ar_valid&&!d.ar_ready;oldAR=d.ar_address;oldARLen=d.ar_len;oldARID=d.ar_id;
  heldAW=d.aw_valid&&!d.aw_ready;oldAW=d.aw_address;oldAWLen=d.aw_len;
  heldW=d.w_valid&&!d.w_ready;oldWLast=d.w_last;for(unsigned i=0;i<8;i++)oldW[i]=d.w_data[i];
  if(d.ar_valid&&d.ar_ready){unsigned id=d.ar_id;check(id<2&&!rb[id].active,"unexpected read owner");check(d.ar_size==5&&d.ar_burst==1&&d.ar_len<16&&((d.ar_address&4095)+(d.ar_len+1)*32)<=4096,"read attrs/page");rb[id]={true,d.ar_address,unsigned(d.ar_len)+1,0};for(unsigned i=0;i<(d.ar_len+1)*8;i++)check(mem.count(d.ar_address+i*4),"read outside packed input");arCount++;}
  if(d.r_valid&&d.r_ready){check(r.active,"R without owner");r.pos++;rCount++;pendingR=false;if(d.r_last)r.active=false;}
  if(d.aw_valid&&d.aw_ready){check(lastTile&&!awSeen&&!pendingB,"unexpected output AW");check(d.aw_id==0,"AWID must be local zero");check(d.aw_address==outputAddress+uint64_t(doneW)*32&&d.aw_len+1==writeBurst()&&d.aw_size==5&&d.aw_burst==1,"output AW attrs");awSeen=true;awCount++;}
  if(d.w_valid&&d.w_ready){check(lastTile&&burstW<writeBurst()&&!pendingB,"unexpected output W");check(d.w_strb==0xffffffffu&&d.w_last==(burstW+1==writeBurst()),"output W metadata");if(!awSeen)wBeforeAW++;for(unsigned i=0;i<8;i++){unsigned wi=(doneW+burstW)*8+i;float actual=val(d.w_data[i]),want=val(expectedOut[wi/16][wi%16]);check(std::isfinite(actual)&&std::fabs(double(actual)-want)<=5e-7*std::max(1.,std::fabs(double(want))),"write data independent PWL/NR oracle");double exact=nextIdeal[wi%16]>0?nextIdealNum[wi/16][wi%16]/nextIdeal[wi%16]:0;double err=std::fabs(actual-exact);worstOutputAbs=std::max(worstOutputAbs,err);worstOutputScaled=std::max(worstOutputScaled,err/std::max(1.,std::fabs(exact)));check(worstOutputScaled<0.002,"true-exp error bound");mem[outputAddress+uint64_t(wi)*4]=d.w_data[i];}burstW++;wCount++;}
  if(d.b_valid&&d.b_ready){check(awSeen&&burstW==writeBurst(),"B before complete write");doneW+=burstW;burstW=0;awSeen=pendingB=false;bdelay=0;bCount++;jobBs++;}
#ifdef FSA_NM37_READ_CONTENTION
  if(!d.reset){totalXDReads+=d.xd_done;totalReadOverlap+=d.read_overlap;}
#endif
#ifdef FSA_NM37_WRITE_CONTENTION
  if(!d.reset){totalXDWrites+=d.xd_write_done;totalWriteOverlap+=d.write_overlap;}
#endif
#ifdef FSA_NM37_STARTUP_PATH
  // AXI period four fixture ticks, APB period six: 150:100 clock ratio.
  for(unsigned sub=0;sub<4;sub++){
   if(++apbTick%3==0)d.apb_clock=!d.apb_clock;
   d.clk=sub<2;d.eval();
   if(sub==0){d.r_valid=pendingR;d.b_valid=pendingB;}
  }
  cycle++;
#else
  d.clk=1;d.eval();d.r_valid=pendingR;d.b_valid=pendingB;d.clk=0;d.eval();cycle++;
#endif
 }
 void reset(){check(!rb[0].active&&!rb[1].active&&!pendingR&&!awSeen&&!pendingB&&!burstW,"reset while bus active");d.s_aw_valid=d.s_w_valid=d.s_ar_valid=0;d.s_b_ready=d.s_r_ready=0;d.reset=1;
#ifdef FSA_NM37_STARTUP_PATH
 d.apb_complete=0;
#endif
heldAR=heldAW=heldW=false;badB=badID=false;for(unsigned i=0;i<4;i++)step();d.reset=0;for(unsigned i=0;i<96;i++){eval();check(!d.initialized,"startup opened before 96 flush edges");
#ifndef FSA_NM37_FULL_PATH
check(!d.s_aw_ready&&!d.s_w_ready&&!d.s_ar_ready,"direct control opened before initialization");
#endif
step();}eval();check(d.initialized,"startup did not open after 96 flush edges");check(!d.protocol_error&&!d.busy,"reset flush");
#ifdef FSA_NM37_STARTUP_PATH
 for(unsigned i=0;i<17;i++){step();check(!d.startup_ready&&!d.ar_valid&&!d.aw_valid&&!d.w_valid,"traffic before APB completion");startupChecks++;}
 d.apb_complete=1;
 unsigned guard=0;while(!d.startup_ready){step();check(++guard<30,"HBM startup did not open");}
 check(d.apb_reset_n&&d.axi_reset_n,"traffic before reset release");
#endif
histNum.clear();histIdealNum.clear();histMax={};histDen={};histValid=0;idealDen={};}
 unsigned write(uint64_t addr,uint32_t value,unsigned order=0){d.s_aw_address=0x9000ULL+addr;d.s_aw_id=control_id(writes);d.s_aw_len=0;d.s_aw_size=2;d.s_aw_burst=1;d.s_aw_lock=0;d.s_w_last=1;d.s_w_data=value;d.s_w_strb=15;d.s_b_ready=0;bool aw=false,w=false;for(unsigned n=0;;n++){d.s_aw_valid=!aw&&(order!=2||n>=3);d.s_w_valid=!w&&(order!=1||n>=3);eval();bool af=d.s_aw_valid&&d.s_aw_ready,wf=d.s_w_valid&&d.s_w_ready;step();aw|=af;w|=wf;if(aw&&w)break;check(n<100,"MMIO AW/W timeout");}d.s_aw_valid=d.s_w_valid=0;unsigned guard=0;while(!d.s_b_valid){step();check(++guard<100,"MMIO B timeout");}unsigned resp=d.s_b_resp;check(d.s_b_id==control_id(writes),"AXI BID not returned");for(unsigned i=0;i<3;i++){step();check(d.s_b_valid&&d.s_b_resp==resp&&d.s_b_id==control_id(writes),"MMIO B stall changed");}d.s_b_ready=1;step();d.s_b_ready=0;writes++;return resp;}
 uint32_t read(uint64_t addr,unsigned expected=0){d.s_ar_address=0x9000ULL+addr;d.s_ar_id=control_id(reads);d.s_ar_len=0;d.s_ar_size=2;d.s_ar_burst=1;d.s_ar_lock=0;d.s_ar_valid=1;d.s_r_ready=0;for(unsigned n=0;;n++){eval();bool fire=d.s_ar_ready;step();if(fire)break;check(n<100,"MMIO AR timeout");}d.s_ar_valid=0;unsigned guard=0;while(!d.s_r_valid){step();check(++guard<100,"MMIO R timeout");}uint32_t data=d.s_r_data;check(d.s_r_resp==expected&&d.s_r_id==control_id(reads)&&d.s_r_last,"AXI read response/id/last");if(addr==8&&(data&4)){check(!(data&8),"DONE overlaps ERROR");check(lastTile?doneW==valueDim*2:doneW==0,"STATUS DONE before final B response");check(!awSeen&&!pendingB&&!burstW,"STATUS DONE while write response pending");}for(unsigned i=0;i<3;i++){step();check(d.s_r_valid&&d.s_r_data==data&&d.s_r_id==control_id(reads)&&d.s_r_last,"MMIO R snapshot changed");}d.s_r_ready=1;step();d.s_r_ready=0;reads++;return data;}
 std::array<uint32_t,26> prepare(Tile&t,Desc p,bool fresh,bool last,unsigned vd,unsigned seed){
  check(!d.busy,"prepare while busy");oracle(t,p);online_oracle(fresh);lastTile=last;valueDim=vd;doneW=burstW=jobBs=bdelay=0;valueData.assign(vd,{});nextNum.assign(vd,{});nextIdealNum.assign(vd,{});expectedOut.assign(vd,{});
  for(unsigned s=0;s<t.count;s++)for(unsigned kind=0;kind<2;kind++)for(unsigned j=0;j<N;j++)for(unsigned r=0;r<N;r+=2){auto&slice=t.slices[s];uint16_t lo=half(kind?slice.k[j][r]:slice.q[15-j][r]),hi=half(kind?slice.k[j][r+1]:slice.q[15-j][r+1]);mem[qkAddress+(s*32+kind*16+j)*32+r*2]=uint32_t(lo)|(uint32_t(hi)<<16);}
  for(unsigned f=0;f<vd;f++)for(unsigned k=0;k<N;k++){
#ifdef FSA_CAPTURED_QKV
valueData[f][k]=bits(capturedV[k*vd+f]);
#else
valueData[f][k]=bits(float(int((f*3+k*7+seed*5)%17)-8));
#endif
mem[valueAddress+(f*16+k)*4]=valueData[f][k];}
  for(unsigned f=0;f<vd;f++)for(unsigned l=0;l<N;l++){bool old=!fresh&&(histValid&(1u<<l));float num=std::fma(old?val(histNum[f][l]):0.f,val(alpha[l]),0.f);double exact=old?histIdealNum[f][l]*std::exp(double(val(histMax[l]))-val(nextMax[l])):0;for(unsigned k=0;k<N;k++){bool keep=expectedKeep[k]&(1u<<l);num=std::fma(keep?val(weights[k][l]):0.f,keep?val(valueData[f][k]):0.f,num);if(keep)exact+=std::exp(double(val(expectedScores[k][l]))-val(nextMax[l]))*val(valueData[f][k]);}nextNum[f][l]=bits(num);nextIdealNum[f][l]=exact;expectedOut[f][l]=(nextValid&(1u<<l))?bits(std::fma(num,nr(val(nextDen[l])),0.f)):0;}
  if(job==0){
   auto dump=[&](const char*name,const std::vector<uint32_t>&data){FILE*f=std::fopen(name,"wb");check(f,"input dump");for(auto x:data){unsigned char b[4]={uint8_t(x),uint8_t(x>>8),uint8_t(x>>16),uint8_t(x>>24)};check(std::fwrite(b,1,4,f)==4,"input dump write");}std::fclose(f);};
   std::vector<uint32_t> q,k,v;for(unsigned row=0;row<16;row++)for(unsigned sl=0;sl<t.count;sl++)for(unsigned r=0;r<16;r++){q.push_back(bits(t.slices[sl].q[row][r]));k.push_back(bits(t.slices[sl].k[row][r]));}for(unsigned row=0;row<16;row++)for(unsigned f=0;f<vd;f++)v.push_back(valueData[f][row]);dump("q-fp32.bin",q);dump("k-fp32.bin",k);dump("v-fp32.bin",v);
   FILE*f=std::fopen("metadata.json","w");check(f,"metadata dump");std::fprintf(f,"{\"query_rows\":16,\"key_rows\":16,\"head_dim\":%u,\"value_dim\":%u,\"causal\":%s,\"query_base\":%u,\"key_base\":%u,\"query_end\":%u,\"kv_length\":%u}\n",16*t.count,vd,p.causal?"true":"false",p.qb,p.kb,p.qe,p.kv);std::fclose(f);
  }
  std::array<uint32_t,26>a{};a[0]=t.count*16;a[1]=vd;a[2]=fresh|(last<<1)|(p.causal<<2);a[3]=p.qb;a[4]=p.qe;a[5]=p.kb;a[6]=p.kv;uint64_t fields[]={qkAddress,valueAddress,outputAddress,0,0x100000,7};for(unsigned i=0;i<6;i++){a[7+2*i]=fields[i];a[8+2*i]=fields[i]>>32;}a[19]=++job;a[20]=91;return a;
 }
 void submit(const std::array<uint32_t,26>&a){for(unsigned i=0;i<26;i++)check(write(0x80+i*4,a[i],i%3)==0,"shadow write");check(write(12,1)==0,"START write");check(read(16)==job,"submitted id");}
 void finish(){unsigned st=0,guard=0;do{st=read(8);check(!(st&8),"unexpected hardware error STATUS");check(++guard<30000,"STATUS completion timeout");}while(!(st&4));check((st&15)==4&&read(20)==job,"completion STATUS/id");check(lastTile?doneW==valueDim*2:doneW==0,"completion before output write responses");if(lastTile){jobs++;if(jobs==1){FILE*f=std::fopen("attention-output.bin","wb");check(f,"output dump");for(unsigned i=0;i<valueDim*16;i++){uint32_t x=mem[outputAddress+i*4];unsigned char b[4]={uint8_t(x),uint8_t(x>>8),uint8_t(x>>16),uint8_t(x>>24)};std::fwrite(b,1,4,f);}std::fclose(f);f=std::fopen("attention-expected.bin","wb");check(f,"oracle dump");for(auto&r:expectedOut)for(auto x:r){unsigned char b[4]={uint8_t(x),uint8_t(x>>8),uint8_t(x>>16),uint8_t(x>>24)};std::fwrite(b,1,4,f);}std::fclose(f);}}
  histNum=nextNum;histIdealNum=nextIdealNum;histMax=nextMax;histDen=nextDen;histValid=nextValid;idealDen=nextIdeal;tiles++;check(write(12,2)==0&&read(8)==0,"completion ACK");
 }
};
int main(){Bench b;b.reset();b.check(b.read(0)==0x53413031&&b.read(4)==1,"MMIO capability");auto run=[&](Tile&t,Desc p,bool fresh,bool last,unsigned vd,unsigned seed){b.submit(b.prepare(t,p,fresh,last,vd,seed));b.finish();};
#ifdef FSA_CAPTURED_QKV
 const char*root=std::getenv("FSA_CAPTURE_ROOT");b.check(root,"missing capture root");
 auto load=[&](unsigned index,const char*kind){char path[4096];std::snprintf(path,sizeof(path),"%s/case%02u/%s_input.bin",root,index,kind);FILE*f=std::fopen(path,"rb");b.check(f,"capture open");std::vector<float>a(16*128);for(auto&v:a){unsigned char x[4];b.check(std::fread(x,1,4,f)==4,"capture short");v=val(uint32_t(x[0])|(uint32_t(x[1])<<8)|(uint32_t(x[2])<<16)|(uint32_t(x[3])<<24));b.check(std::isfinite(v),"capture finite");}b.check(std::fgetc(f)==EOF,"capture oversized");std::fclose(f);return a;};
 const char*descriptors=std::getenv("FSA_CAPTURE_DESCRIPTORS");
 FILE*desc=descriptors?std::fopen(descriptors,"r"):nullptr;
 b.check(!descriptors || desc,"capture descriptors open");
 unsigned index=0,qb=0,qe=5,kv=5;
 while(true){
  if(desc){int n=std::fscanf(desc,"%u %u %u",&qb,&qe,&kv);if(n==EOF)break;b.check(n==3,"descriptor row");}
  else if(index>=28)break;
  b.check(qe>qb && qe-qb<=16 && kv<=16 && qe==kv,"capture descriptor bounds");
  auto q=load(index,"q"),k=load(index,"k");capturedV=load(index,"v");Tile t{};t.count=8;
  for(unsigned sl=0;sl<8;sl++){
   auto&a=t.slices[sl];
   for(unsigned row=0;row<16;row++)for(unsigned f=0;f<16;f++){
    a.q[row][f]=q[row*128+sl*16+f];a.k[row][f]=k[row*128+sl*16+f];
    b.check(a.q[row][f]==from_half(half(a.q[row][f]))&&a.k[row][f]==from_half(half(a.k[row][f])),"capture not exact normal FP16");
   }
   for(unsigned row=0;row<16;row++)for(unsigned col=0;col<16;col++){
    float v=0;for(int f=15;f>=0;f--)v=std::fma(a.q[row][f],a.k[col][f],v);
    a.partial[row][col]=bits(v);t.sums[row][col]=sl==0?v:std::fma(t.sums[row][col],1.f,v);
   }
  }
  run(t,{qb,qe,0,kv,true},true,true,128,0);
  std::printf("PASS: captured Qwen case=%u completed; cumulative mixed error=%.9g\n",index,b.worstOutputScaled);
  index++;
 }
 if(desc)std::fclose(desc);b.check(index>0,"no captured jobs");
 std::printf("PASS: real Qwen captures through packaged RTL: tiles=%u jobs=%u mixed=%.9g abs=%.9g cycles=%u; no board/model-wide RTL claim\n",b.tiles,b.jobs,b.worstOutputScaled,b.worstOutputAbs,b.cycle);
 return 0;
#endif
 // Full addresses with matching low bytes must never alias control registers.
 {unsigned ar=b.arCount,w=b.wCount;
  b.check(b.write(high_control_offset+12,1)==2,"high address aliased START");
  b.check(b.write(0x100c,1)==2,"neighbor page aliased START");
  b.check(b.read(high_control_offset,2)==0,"high page aliased capability");
  b.check(b.read(8)==0&&b.arCount==ar&&b.wCount==w,"invalid page started work");
 }
 {Tile t=make_tile(1,11);run(t,{0,16,0,16,false},true,true,16,3);}
 for(unsigned count:{1u,4u,8u})for(bool causal:{false,true}){Tile t=make_tile(count,11);run(t,{7,12,0,9,causal},true,true,count*16,3);}
 {Tile t=make_tile(4,15);run(t,{0,16,0,16,false},true,true,16,2);}
 {Tile t=make_tile(1,13);run(t,{0,16,0,0,true},true,true,16,1);run(t,{0,0,0,16,false},true,true,16,1);}
 for(unsigned count:{1u,4u,8u})for(bool causal:{false,true}){for(unsigned k=0;k<3;k++){Tile t=make_tile(count,41+k),q=make_tile(count,41);for(unsigned s=0;s<count;s++){for(unsigned l=0;l<N;l++)for(unsigned r=0;r<N;r++)t.slices[s].q[l][r]=q.slices[s].q[l][r];for(unsigned l=0;l<N;l++)for(unsigned j=0;j<N;j++){float v=0;for(int r=N-1;r>=0;r--)v=std::fma(t.slices[s].q[l][r],t.slices[s].k[j][r],v);t.slices[s].partial[l][j]=bits(v);t.sums[l][j]=s==0?v:std::fma(t.sums[l][j],1.f,v);}}run(t,{causal?24u:0u,causal?25u:13u,k*16,45,causal},k==0,k==2,count*16,k);}}
 // Valid register encoding, invalid compute semantics: no memory side effects.
 b.reset();{Tile t=make_tile(1,11);auto a=b.prepare(t,{0,16,0,16,false},true,true,16,2);a[0]=32;unsigned ar=b.arCount,w=b.wCount;b.submit(a);unsigned st=0;for(unsigned i=0;i<100;i++){st=b.read(8);if(st&8)break;}b.check((st&8)&&!(st&4)&&b.arCount==ar&&b.wCount==w,"core-invalid descriptor did not fault before memory");b.check(b.read(24)==1&&b.write(12,2)==2,"core fault not sticky");b.rejects++;}
 b.reset();
 // A final write response failure must never become MMIO DONE, even when every
 // output byte has already been written. Error recovery requires reset.
 {Tile t=make_tile(1,13);auto a=b.prepare(t,{0,16,0,16,false},true,true,16,3);b.badB=true;b.badBAt=2;b.submit(a);unsigned st=0;for(unsigned i=0;i<10000;i++){st=b.read(8);b.check(!(st&4),"failed B published DONE");if(st&8)break;}b.check((st&8)&&b.doneW==32&&b.jobBs==3,"final-B error fixture");b.check(b.read(24)==1&&b.write(12,2)==2,"B fault not sticky");b.rejects++;}
 b.reset();{Tile t=make_tile(1,13);run(t,{0,16,0,16,false},true,true,16,4);}
 // A forged caller aperture cannot authorize high physical addresses.
 for(unsigned word:{7u,9u,11u}){
  b.reset();Tile t=make_tile(1,11);auto a=b.prepare(t,{0,16,0,16,false},true,true,16,2);
  a[word]=0x10000000;a[15]=0xffffffffu;a[16]=1; // caller claims almost 8GiB
  unsigned ar=b.arCount,w=b.wCount;b.submit(a);unsigned st=0;
  for(unsigned i=0;i<100;i++){st=b.read(8);if(st&8)break;}
  b.check((st&8)&&!(st&4)&&b.arCount==ar&&b.wCount==w,"physical aperture fault issued memory or DONE");
  b.check(b.read(24)==1&&b.write(12,2)==2,"physical fault not sticky");b.rejects++;
 }
 #ifndef FSA_NM37_MEMORY_PATH
 // Final wrong BID is consumed/quarantined, never delivered as writer success.
 // This ends the run: the legitimate outstanding response has not arrived;
 // only a coordinated fabric reset or that real response can drain ownership.
 b.reset();{Tile t=make_tile(1,13);auto a=b.prepare(t,{0,16,0,16,false},true,true,16,3);
  b.badID=true;b.badBAt=2;b.submit(a);unsigned st=0;
  for(unsigned i=0;i<10000;i++){st=b.read(8);b.check(!(st&4),"wrong BID published DONE");if(st&8)break;}
  b.check((st&8)&&b.doneW==32&&b.jobBs==3,"wrong final-BID fixture");
  b.check(b.read(24)==1&&b.write(12,2)==2,"wrong BID fault not sticky");b.rejects++;
 }
 #endif
#ifdef FSA_NM37_READ_CONTENTION
 b.check(totalXDReads>0&&totalReadOverlap>0,"no actual XDMA-side read contention");
 std::printf("PASS: synthetic XDMA-side reads completed=%u simultaneous AR demand cycles=%u\n",totalXDReads,totalReadOverlap);
#endif
#ifdef FSA_NM37_WRITE_CONTENTION
 b.check(totalXDWrites>0&&totalWriteOverlap>0,"no actual XDMA-side write contention");
 std::printf("PASS: synthetic XDMA-side writes completed=%u simultaneous AW demand cycles=%u\n",totalXDWrites,totalWriteOverlap);
#endif
#ifdef FSA_NM37_STARTUP_PATH
 b.check(startupChecks>0,"startup never tested");
 std::printf("PASS: generated HBM startup with 150:100 independently phased clocks; blocked-before-completion checks=%u\n",startupChecks);
#endif
 std::printf("PASS: full-address AXI control attention tiles=%u final_jobs=%u rejects=%u AXIL_writes=%u AXIL_reads=%u AR=%u Rbeats=%u AW=%u Wbeats=%u B=%u WbeforeAW=%u cycles=%u true_exp_mixed_error=%.9g abs=%.9g; real 26word/START/STATUS/ACK, AXI memory, sliced QK/PWL64/PV/NR\n",b.tiles,b.jobs,b.rejects,b.writes,b.reads,b.arCount,b.rCount,b.awCount,b.wCount,b.bCount,b.wBeforeAW,b.cycle,b.worstOutputScaled,b.worstOutputAbs);
}
