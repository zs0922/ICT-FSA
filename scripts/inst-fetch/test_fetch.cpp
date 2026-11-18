#include "VInstructionFetch.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <random>
static void require(bool x,const char *m) {if(!x) throw std::runtime_error(m);}
static void tick(VInstructionFetch &d) {d.clock=0;d.eval();d.clock=1;d.eval();d.clock=0;d.eval();}
static void reset(VInstructionFetch &d) {
 d.io_start_valid=0;d.io_ar_ready=0;d.io_r_valid=0;d.io_out_ready=0;d.reset=1;
 for(int i=0;i<4;i++)tick(d);d.reset=0;tick(d);
}
static uint32_t value(uint32_t addr) {return (addr/4)*1664525u+1013904223u;}
int main(int argc,char **argv) {
 Verilated::commandArgs(argc,argv);VInstructionFetch d;reset(d);std::mt19937 rng(7251);
 unsigned jobs=0,words=0;
 for(unsigned n:{1u,7u,8u,9u,31u,32u,33u,127u,128u,129u,1024u,70529u}) {
  uint32_t base=(jobs%2)?0xfe0u:0x2000u;
  require(d.io_start_ready,"not ready for next job");
  d.io_start_valid=1;d.io_start_bits_address=base;d.io_start_bits_words=n;tick(d);d.io_start_valid=0;
  uint32_t pendingAddr=0;unsigned pending=0,received=0;bool held=false;
  bool arStalled=false,outStalled=false;uint32_t oldAddress=0,oldLen=0,oldWord=0;
  for(unsigned cycles=0;cycles<3000000 && !d.io_done;cycles++) {
   d.io_ar_ready=(rng()%4)!=0;d.io_out_ready=(rng()%3)!=0;
   if(pending && (held || rng()%3)) {
    d.io_r_valid=1;d.io_r_bits_last=pending==1;d.io_r_bits_resp=0;
    for(unsigned i=0;i<8;i++)d.io_r_bits_data[i]=value(pendingAddr+4*i);
   } else d.io_r_valid=0;
   d.eval();
   if(arStalled) require(d.io_ar_valid && d.io_ar_bits_address==oldAddress && d.io_ar_bits_len==oldLen,"AR changed under backpressure");
   if(outStalled) require(d.io_out_valid && d.io_out_bits==oldWord,"word changed under backpressure");
   arStalled=d.io_ar_valid&&!d.io_ar_ready;oldAddress=d.io_ar_bits_address;oldLen=d.io_ar_bits_len;
   outStalled=d.io_out_valid&&!d.io_out_ready;oldWord=d.io_out_bits;
   bool af=d.io_ar_valid&&d.io_ar_ready,rf=d.io_r_valid&&d.io_r_ready;
   uint32_t aa=d.io_ar_bits_address;unsigned ab=d.io_ar_bits_len+1;
   if(d.io_out_valid && d.io_out_ready) {
    require(received<n,"extra word");require(d.io_out_bits==value(base+4*received),"data mismatch");received++;
   }
   held=d.io_r_valid&&!d.io_r_ready;
   tick(d);
   if(rf){require(pending,"unexpected R");pending--;pendingAddr+=32;}
   if(af){require(!pending,"multiple bursts outstanding");require(ab<=16,"burst too long");require((aa%4096)+ab*32<=4096,"4K crossing");pending=ab;pendingAddr=aa;}
   require(!d.io_error,"unexpected error");
  }
  require(d.io_done && received==n && d.io_emitted==n,"completion mismatch");
  require(!d.io_busy,"busy after complete");jobs++;words+=received;
 }
 // Reject malformed descriptors without AR or output; reset is required.
 for(unsigned count:{0u,1048577u}) {
  reset(d);d.io_start_valid=1;d.io_start_bits_address=0;d.io_start_bits_words=count;tick(d);d.io_start_valid=0;
  require(d.io_error&&!d.io_ar_valid&&!d.io_out_valid&&!d.io_start_ready,"invalid descriptor accepted");
 }
 reset(d);d.io_start_valid=1;d.io_start_bits_address=4;d.io_start_bits_words=16;tick(d);d.io_start_valid=0;
 require(d.io_error,"unaligned descriptor accepted");
 reset(d);d.io_start_valid=1;d.io_start_bits_address=0xffffffe0u;d.io_start_bits_words=16;tick(d);d.io_start_valid=0;
 require(d.io_error&&!d.io_ar_valid,"address overflow accepted");
 // SLVERR / malformed RLAST poison output rather than silently execute data.
 for(unsigned kind=0;kind<2;kind++) {
  reset(d);d.io_start_valid=1;d.io_start_bits_address=0;d.io_start_bits_words=16;tick(d);d.io_start_valid=0;
  d.io_ar_ready=1;tick(d);d.io_ar_ready=0;d.io_r_valid=1;d.io_r_bits_resp=kind==0?2:0;d.io_r_bits_last=kind==1;tick(d);d.io_r_valid=0;
  require(d.io_error&&!d.io_out_valid&&!d.io_start_ready,"bad R accepted");
 }
 printf("PASS: %u repeated jobs, %u ordered words; randomized AR/R/output stalls, 4K split, partial beat, invalid descriptors and bus errors\n",jobs,words);
}
