#include "VAttentionOutputWrite.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <cstring>
#include <vector>
void ck(bool b,const char*m){if(!b){std::fprintf(stderr,"FAIL: %s\n",m);std::exit(1);}}
struct Bench {
 VAttentionOutputWrite d; std::mt19937 rng{46231};
 std::vector<uint8_t> captured; bool sawWBeforeAW=false,sawAWBeforeW=false,sawDelayedB=false; unsigned busage=0;
 unsigned cycles=0,jobs=0,words=0,bursts=0,stalls=0,rejects=0;
 uint64_t base=0; unsigned dim=16,serial=0,inputs=0,retired=0,wcount=0,age=0,mode=0;
 bool awseen=false,bpending=false,awheld=false,wheld=false;
 uint64_t heldaddr=0; unsigned heldlen=0,heldsize=0,heldburst=0,heldlast=0; uint32_t heldstrb=0;
 std::array<uint32_t,8> helddata{};
 uint32_t word(unsigned index){if(serial==1){float v=float((index%16)*1000+index/16);uint32_t bits;std::memcpy(&bits,&v,4);return bits;}return 0x3f000000u|((serial*4096+index*3+1)&0x7fffff);}
 unsigned length(){return std::min({16u,dim*2-retired,unsigned((4096-((base+retired*32)&4095))/32)});}
 void eval(){d.clock=0;d.eval();} void tick(){d.clock=1;d.eval();d.clock=0;d.eval();cycles++;}
 void reset(){ck(!awseen&&!wcount&&!bpending,"test reset requires drained bus");d.reset=1;d.io_start_valid=0;d.io_in_valid=0;d.io_aw_ready=0;d.io_w_ready=0;d.io_b_valid=0;tick();tick();d.reset=0;eval();ck(d.io_start_ready&&!d.io_error,"reset");awheld=wheld=false;}
 void begin(uint64_t addr,unsigned n,unsigned fault=0){base=addr;dim=n;mode=fault;inputs=retired=wcount=age=busage=0;awseen=bpending=awheld=wheld=false;serial++;d.io_start_valid=1;d.io_start_bits_address=addr;d.io_start_bits_valueDim=n;eval();ck(d.io_start_ready,"start ready");tick();d.io_start_valid=0;}
 bool step(bool badResponse=false,unsigned forcedStall=0){
  d.io_start_bits_address=~base;d.io_start_bits_valueDim=3;
  // Input uses a deterministic independent feature/query oracle, with random gaps.
  d.io_in_valid=inputs<dim&&(rng()%4!=0);d.io_in_bits_index=inputs;
  for(unsigned w=0;w<16;w++)d.io_in_bits_data[w]=word(inputs*16+w);
  d.io_aw_ready=(rng()%3!=0)&&!(forcedStall==1&&retired==0&&busage<100);
  d.io_w_ready=(rng()%3!=0)&&!(forcedStall==2&&retired==0&&busage<100);
  if(awseen&&wcount==length()&&!bpending&&rng()%5==0&&!(forcedStall==3&&retired==0&&busage<160))bpending=true;
  d.io_b_valid=bpending;
  bool badThis=badResponse&&((mode==1&&retired==0)||(mode==2&&retired>=16)||(mode==3&&retired+length()==dim*2));
  d.io_b_bits_resp=badThis?2:0;eval();
  if(awheld)ck(d.io_aw_valid&&d.io_aw_bits_address==heldaddr&&d.io_aw_bits_len==heldlen&&d.io_aw_bits_size==heldsize&&d.io_aw_bits_burst==heldburst,"AW changed under backpressure");
  awheld=d.io_aw_valid&&!d.io_aw_ready;heldaddr=d.io_aw_bits_address;heldlen=d.io_aw_bits_len;heldsize=d.io_aw_bits_size;heldburst=d.io_aw_bits_burst;
  if(wheld){ck(d.io_w_valid&&d.io_w_bits_last==heldlast&&d.io_w_bits_strb==heldstrb,"W control changed under backpressure");for(unsigned w=0;w<8;w++)ck(d.io_w_bits_data[w]==helddata[w],"W data changed under backpressure");}
  wheld=d.io_w_valid&&!d.io_w_ready;heldlast=d.io_w_bits_last;heldstrb=d.io_w_bits_strb;for(unsigned w=0;w<8;w++)helddata[w]=d.io_w_bits_data[w];
  if(awheld||wheld)stalls++;
  if(d.io_aw_valid||d.io_w_valid)ck(inputs==dim,"AXI exposed before complete tile validation");
  if(d.io_w_valid){ck(wcount<length(),"extra W beat");ck(d.io_w_bits_strb==UINT32_MAX,"full byte enables required");ck(bool(d.io_w_bits_last)==(wcount+1==length()),"WLAST wrong");for(unsigned w=0;w<8;w++)ck(d.io_w_bits_data[w]==word((retired+wcount)*8+w),"feature/query payload packing");}
  bool in=d.io_in_valid&&d.io_in_ready,aw=d.io_aw_valid&&d.io_aw_ready,w=d.io_w_valid&&d.io_w_ready,b=d.io_b_valid&&d.io_b_ready,done=d.io_done;
  if(d.io_b_ready)ck(awseen&&wcount==length(),"B ready before AW/W complete");
  if(done)ck(retired==dim*2&&!awseen&&!wcount&&!bpending&&!d.io_error,"done before successful final B");
  if(aw){ck(!awseen,"second AW before response");ck(d.io_aw_bits_address==base+retired*32,"AW address");ck(d.io_aw_bits_len+1==length(),"burst/page split length");ck(d.io_aw_bits_size==5&&d.io_aw_bits_burst==1,"AXI SIZE/BURST");ck((d.io_aw_bits_address&4095)+length()*32<=4096,"4KB crossing");awseen=true;bursts++;}
  if(w){if(serial==1)for(unsigned k=0;k<8;k++)for(unsigned j=0;j<4;j++)captured.push_back(uint8_t(d.io_w_bits_data[k]>>(j*8)));wcount++;words+=8;}
  if(forcedStall==1&&wcount==length()&&!awseen)sawWBeforeAW=true;
  if(forcedStall==2&&awseen&&wcount==0)sawAWBeforeW=true;
  if(forcedStall==3&&awseen&&wcount==length()&&busage>=140&&!b)sawDelayedB=true;
  if(in)inputs++;
  if(b){ck(awseen&&wcount==length(),"B without completed burst");retired+=length();awseen=false;wcount=0;bpending=false;}
  if(!badResponse)ck(!d.io_error,"legal task error");
  tick();age++;if(inputs==dim)busage++;return done;
 }
 void run(uint64_t addr,unsigned n,unsigned stall=0){begin(addr,n);bool done=false;for(unsigned c=0;c<30000&&!done;c++)done=step(false,stall);ck(done&&inputs==dim&&retired==dim*2,"write completion timeout/count");eval();ck(d.io_start_ready&&!d.io_busy,"task retirement");jobs++;}
 void sticky(){for(unsigned c=0;c<12;c++){d.io_start_valid=1;d.io_in_valid=1;d.io_aw_ready=d.io_w_ready=1;d.io_b_valid=0;eval();ck(d.io_error&&!d.io_start_ready&&!d.io_aw_valid&&!d.io_w_valid&&!d.io_done,"fault reopened transaction/done");tick();}d.io_start_valid=0;rejects++;reset();}
 void rejectDesc(uint64_t addr,unsigned n){begin(addr,n);for(unsigned c=0;c<5;c++){eval();ck(!d.io_aw_valid&&!d.io_w_valid,"bad descriptor emitted write");tick();}ck(d.io_error,"bad descriptor accepted");sticky();}
 void rejectIndex(unsigned at){begin(0x1000,16);d.io_in_valid=1;for(unsigned i=0;i<=at;i++){d.io_in_bits_index=i==at?i+1:i;for(unsigned w=0;w<16;w++)d.io_in_bits_data[w]=word(i*16+w);eval();ck(d.io_in_ready,"input readiness");ck(!d.io_aw_valid&&!d.io_w_valid,"partial invalid tile emitted write");tick();}d.io_in_valid=0;eval();ck(d.io_error,"bad index accepted");sticky();}
 void rejectResponse(unsigned which){begin(0x1000,64,which);for(unsigned c=0;c<30000&&!d.io_error;c++)step(true);ck(d.io_error&&!awseen&&!wcount&&!bpending&&!d.io_done,"B error not drained and fail stop");sticky();}
};
int main(int argc,char**argv){Bench b;b.reset();for(unsigned dim:{16u,64u,128u})for(unsigned j=0;j<6;j++)b.run(j%2?0x2000-32*(1+j):0x1000+j*32,dim,j%4);
 b.run(UINT64_MAX-1023,16);
 ck(b.sawWBeforeAW&&b.sawAWBeforeW&&b.sawDelayedB,"deterministic independent channel stalls not exercised");
 if(argc>1){ck(b.captured.size()==1024,"binary capture size");FILE*f=std::fopen(argv[1],"wb");ck(f,"open capture");ck(std::fwrite(b.captured.data(),1,b.captured.size(),f)==b.captured.size(),"write capture");std::fclose(f);}
 for(unsigned n:{0u,15u,32u,255u})b.rejectDesc(0x1000,n);b.rejectDesc(0x1001,16);b.rejectDesc(UINT64_MAX-31,16);
 for(unsigned i:{0u,7u,15u})b.rejectIndex(i);for(unsigned mode:{1u,2u,3u})b.rejectResponse(mode);
 // Partial local tile has no AXI transaction and can safely be discarded by reset.
 b.begin(0x1000,64);for(unsigned c=0;b.inputs<8;c++)b.step();ck(!b.awseen&&!b.wcount&&!b.d.io_aw_valid&&!b.d.io_w_valid,"local reset not quiescent");b.reset();b.run(0x1fe0,128);
 std::printf("PASS: attention output writer bits=256 jobs=%u words=%u bursts=%u stalls=%u rejects=%u cycles=%u; feature-major/query-lane packing, fulltile-before-write, descriptor latching, independent AW/W stalls, delayed/error B, 4KB split, reset only quiescent\n",b.jobs,b.words,b.bursts,b.stalls,b.rejects,b.cycles);
}
