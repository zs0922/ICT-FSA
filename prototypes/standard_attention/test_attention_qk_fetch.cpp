#include "VAttentionQKFetch.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <algorithm>
#include <fstream>
#include <vector>
constexpr unsigned BITS=256, BYTES=32, WORDS=8;
void ck(bool b,const char*m){if(!b){std::fprintf(stderr,"FAIL: %s\n",m);std::exit(1);}}
struct Bench {
 VAttentionQKFetch d;std::mt19937 rng{9271+BITS};unsigned cycles=0,jobs=0,checks=0,bursts=0,stalls=0,rejects=0;
 uint64_t base=0;unsigned dim=16,serial=0,requested=0,returned=0,received=0;
 bool outstanding=false,pending=false,arheld=false,outheld=false;unsigned burstBeats=0,pos=0,fault=0;uint64_t burstAddr=0,araddr=0;unsigned arlen=0,arsize=0,arburst=0,outidx=0;std::array<uint32_t,8>held{}; std::vector<uint32_t> capture;
 uint16_t half(unsigned n,bool negative){if(!n)return 0;unsigned e=31-__builtin_clz(n);return (negative?0x8000:0)|((e+15)<<10)|((n-(1u<<e))<<(10-e));}
 uint16_t lane(unsigned row,unsigned col){unsigned slice=row/32,r=row%32;bool key=r>=16;unsigned entity=key?r-16:15-r;return half(entity*dim+slice*16+col,key);}
 uint32_t word(unsigned index){unsigned row=index/8,col=(index%8)*2;return uint32_t(lane(row,col))|(uint32_t(lane(row,col+1))<<16);}
 void eval(){d.clock=0;d.eval();}void tick(){d.clock=1;d.eval();d.clock=0;d.eval();cycles++;}
 void reset(){ck(!outstanding,"test reset requires no outstanding bus reads");d.reset=1;d.io_start_valid=0;d.io_ar_ready=0;d.io_r_valid=0;d.io_out_ready=0;tick();tick();d.reset=0;eval();ck(d.io_start_ready&&!d.io_error&&!d.io_out_valid,"reset");pending=false;arheld=false;outheld=false;}
 void begin(uint64_t addr,unsigned n,unsigned fail=0){base=addr;dim=n;fault=fail;requested=returned=received=0;outstanding=pending=arheld=outheld=false;serial++;d.io_start_valid=1;d.io_start_bits_address=addr;d.io_start_bits_headDim=n;eval();ck(d.io_start_ready,"start ready");tick();d.io_start_valid=0;}
 bool step(bool expectError=false,bool blockOut=false){
  d.io_start_bits_address=~base;d.io_start_bits_headDim=3; // latched descriptor
  d.io_ar_ready=rng()%3!=0;
  if(outstanding&&!pending&&rng()%4!=0)pending=true;
  d.io_r_valid=pending;
  unsigned len=burstBeats;if(fault==3)len++; // late RLAST after an extra beat
  d.io_r_bits_last=(fault==2?pos==1:pos+1==len);
  d.io_r_bits_resp=(fault==1&&returned==2)||(fault==4&&returned+1==dim*64/BYTES)?2:0;
  for(unsigned w=0;w<WORDS;w++)d.io_r_bits_data[w]=word(unsigned((burstAddr-base)/4)+pos*WORDS+w);
  d.io_out_ready=!blockOut&&rng()%3!=0;eval();
  if(arheld)ck(d.io_ar_valid&&d.io_ar_bits_address==araddr&&d.io_ar_bits_len==arlen&&d.io_ar_bits_size==arsize&&d.io_ar_bits_burst==arburst,"AR descriptor changed under backpressure");
  arheld=d.io_ar_valid&&!d.io_ar_ready;araddr=d.io_ar_bits_address;arlen=d.io_ar_bits_len;arsize=d.io_ar_bits_size;arburst=d.io_ar_bits_burst;if(arheld)stalls++;
  if(outheld){ck(d.io_out_valid&&d.io_out_bits_address==outidx,"output held metadata");for(unsigned w=0;w<8;w++)ck(d.io_out_bits_data[w]==held[w],"output held data");stalls++;}
  outheld=d.io_out_valid&&!d.io_out_ready;outidx=d.io_out_bits_address;for(unsigned w=0;w<8;w++)held[w]=d.io_out_bits_data[w];
  if(d.io_out_valid){ck(!expectError,"bad response leaked output");ck(!outstanding&&returned==dim*64/BYTES,"output before all responses validated");ck(received<2*dim&&d.io_out_bits_address==received,"output index");for(unsigned w=0;w<8;w++)ck(d.io_out_bits_data[w]==word(received*8+w),"QK scratchpad row memory layout");}
  bool ar=d.io_ar_valid&&d.io_ar_ready,r=d.io_r_valid&&d.io_r_ready,o=d.io_out_valid&&d.io_out_ready,done=d.io_done;
  if(ar){ck(!outstanding,"unexpected multiple outstanding read");ck(d.io_ar_bits_address==base+uint64_t(requested)*BYTES,"AR contiguous address");unsigned beats=d.io_ar_bits_len+1;ck(beats==std::min({16u,dim*64/BYTES-requested,unsigned((4096-(d.io_ar_bits_address&4095))/BYTES)}),"burst length/split mismatch");ck((d.io_ar_bits_address&4095)+beats*BYTES<=4096,"burst crosses 4KB");ck(d.io_ar_bits_size==unsigned(__builtin_ctz(BYTES))&&d.io_ar_bits_burst==1,"AXI size/burst");burstAddr=d.io_ar_bits_address;burstBeats=beats;requested+=beats;pos=0;outstanding=true;bursts++;}
  if(r){ck(outstanding,"response without outstanding burst");returned++;pos++;if(d.io_r_bits_last){outstanding=false;pending=false;}else pending=false;}
  if(o){if(serial==1)for(unsigned w=0;w<8;w++)capture.push_back(d.io_out_bits_data[w]);received++;checks+=16;}
  if(!expectError)ck(!d.io_error,"legal read fault");
  tick();return done;
 }
 void run(uint64_t addr,unsigned n){begin(addr,n);bool done=false;for(unsigned c=0;c<20000&&!done;c++)done=step(false,c<40);ck(done&&received==2*dim&&!outstanding,"reader completion timeout/count");eval();ck(d.io_start_ready&&!d.io_busy,"reader did not retire");jobs++;}
 void rejectDesc(uint64_t addr,unsigned n){begin(addr,n);for(unsigned c=0;c<5;c++){d.io_ar_ready=1;d.io_r_valid=0;d.io_out_ready=1;eval();ck(!d.io_ar_valid&&!d.io_out_valid,"invalid descriptor emitted transaction");tick();}ck(d.io_error&&!d.io_start_ready,"bad descriptor not rejected");rejects++;reset();}
 void rejectRead(unsigned mode){begin(0x1000,16,mode);for(unsigned c=0;c<10000;c++){step(true);if(d.io_error&&!outstanding)break;}ck(d.io_error&&!outstanding&&!d.io_out_valid&&!d.io_start_ready,"bad AXI response not fail-stop/drained");for(unsigned c=0;c<8;c++){d.io_start_valid=1;step(true);ck(!d.io_start_ready&&!d.io_ar_valid&&!d.io_out_valid,"fault reopened");}d.io_start_valid=0;rejects++;reset();}
};
int main(int argc,char**argv){Bench b;b.reset();for(unsigned dim:{16u,64u,128u})for(unsigned j=0;j<6;j++)b.run(j%2?0x2000-BYTES*(1+j):0x1000+j*BYTES,dim);
 b.run(UINT64_MAX-1023,16);
 for(unsigned dim:{0u,15u,32u,255u})b.rejectDesc(0x1000,dim);b.rejectDesc(0x1001,16);b.rejectDesc(UINT64_MAX-(BYTES-1),16);
 for(unsigned mode=1;mode<=4;mode++)b.rejectRead(mode);
 // Reset only after all AXI reads have drained; pending local output is safe to discard.
 b.begin(0x1000,16);for(unsigned c=0;c<10000&&!b.d.io_out_valid;c++)b.step(false,true);ck(b.d.io_out_valid&&!b.outstanding,"quiescent reset setup");b.reset();b.run(0x1fc0,64);
 ck(argc==2&&b.capture.size()==256,"capture arguments/size");std::ofstream file(argv[1],std::ios::binary);for(uint32_t v:b.capture)for(unsigned i=0;i<4;i++)file.put(char(v>>(8*i)));file.close();ck(bool(file),"capture write");
 std::printf("PASS: attention QK reader bits=%u jobs=%u words=%u bursts=%u stalls=%u rejects=%u cycles=%u; slice-major reversed-Q/key-row packing, fullfetch-before-output, descriptor latching, randomized AXI/output backpressure, 4KB split, quiescent reset\n",BITS,b.jobs,b.checks,b.bursts,b.stalls,b.rejects,b.cycles);
}
