#include "Vnm37_control_path.h"
#include "verilated.h"
#include <cassert>
#include <cstdio>
Vnm37_control_path d;
void tick(){d.clock=0;d.eval();d.clock=1;d.eval();d.clock=0;d.eval();}
void write(unsigned addr,unsigned data,unsigned expected,bool wfirst){
 d.auto_in_aw_bits_addr=addr;d.auto_in_w_bits_data=data;d.auto_in_w_bits_strb=15;
 d.auto_in_b_ready=0;
 bool aw=false,w=false,done=false;
 for(int i=0;i<400;i++){
  d.auto_in_aw_valid=!aw && (!wfirst||i>=9);
  d.auto_in_w_valid=!w && (wfirst||i>=9);d.eval();
  bool ah=d.auto_in_aw_valid&&d.auto_in_aw_ready,wh=d.auto_in_w_valid&&d.auto_in_w_ready;
  if(d.auto_in_b_valid){assert(d.auto_in_b_bits_resp==expected);done=true;break;}
  tick();aw|=ah;w|=wh;
 }
 assert(done&&aw&&w);d.auto_in_aw_valid=d.auto_in_w_valid=0;
 for(int i=0;i<13;i++){assert(d.auto_in_b_valid&&d.auto_in_b_bits_resp==expected);tick();}
 d.auto_in_b_ready=1;tick();d.auto_in_b_ready=0;
}
unsigned read(unsigned addr,unsigned expected){
 d.auto_in_ar_bits_addr=addr;d.auto_in_ar_valid=1;d.auto_in_r_ready=0;
 bool sent=false,done=false;unsigned value=0;
 for(int i=0;i<400;i++){
  d.eval();bool ah=d.auto_in_ar_valid&&d.auto_in_ar_ready;
  if(d.auto_in_r_valid){assert(d.auto_in_r_bits_resp==expected);value=d.auto_in_r_bits_data;done=true;break;}
  tick();sent|=ah;if(sent)d.auto_in_ar_valid=0;
 }
 assert(done&&sent);
 for(int i=0;i<11;i++){assert(d.auto_in_r_valid&&d.auto_in_r_bits_resp==expected&&d.auto_in_r_bits_data==value);tick();}
 d.auto_in_r_ready=1;tick();d.auto_in_r_ready=0;return value;
}
int main(int argc,char**argv){Verilated::commandArgs(argc,argv);
 d.reset=1;for(int i=0;i<5;i++)tick();d.reset=0;for(int i=0;i<110;i++)tick();
 assert(read(0x9000,0)==0x53413031);
 for(int i=0;i<20;i++){write(0x90cc,100+i,0,i%2);assert(read(0x90cc,0)==unsigned(100+i));}
 write(0x100090cc,123,2,true);assert(read(0x90cc,0)==119);
 read(0x10009000,2);write(0x8000,0,2,false);read(0x8000,2);
 puts("PASS: actual generated buffer+adapter control path: 22 writes, 24 reads; AW/W orders, B/R stalls, full-address rejection, capability and descriptor-shadow roundtrip; memory stalled, no compute claim");
}
