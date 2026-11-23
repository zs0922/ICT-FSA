#include "VAXI4UserYanker.h"
#include "verilated.h"
#include <cassert>
#include <cstdio>
#include <string>
VAXI4UserYanker d;
void tick(){d.clock=0;d.eval();d.clock=1;d.eval();d.clock=0;d.eval();}
void reset(){d.auto_out_b_valid=d.auto_out_r_valid=0;d.auto_in_ar_valid=d.auto_in_aw_valid=d.auto_in_w_valid=0;d.reset=1;for(int i=0;i<4;i++)tick();d.reset=0;tick();}
void request(bool read,unsigned id){
 d.auto_out_ar_ready=d.auto_out_aw_ready=d.auto_out_w_ready=1;
 d.auto_in_ar_bits_id=d.auto_in_aw_bits_id=id;
 d.auto_in_ar_bits_echo_real_last=d.auto_in_aw_bits_echo_real_last=1;
 d.auto_in_ar_bits_size=d.auto_in_aw_bits_size=5;
 if(read)d.auto_in_ar_valid=1;else d.auto_in_aw_valid=1;
 d.eval();assert(read?d.auto_in_ar_ready:d.auto_in_aw_ready);tick();d.auto_in_ar_valid=d.auto_in_aw_valid=0;
 if(!read){d.auto_in_w_valid=1;d.auto_in_w_bits_last=1;d.auto_in_w_bits_strb=0xffffffff;tick();d.auto_in_w_valid=0;}
}
void response(bool read,unsigned id){
 d.auto_in_r_ready=d.auto_in_b_ready=1;
 if(read){d.auto_out_r_valid=1;d.auto_out_r_bits_id=id;d.auto_out_r_bits_last=1;}else{d.auto_out_b_valid=1;d.auto_out_b_bits_id=id;}
 d.eval();assert(read?d.auto_in_r_valid:d.auto_in_b_valid);tick();d.auto_out_r_valid=d.auto_out_b_valid=0;
}
int main(int argc,char**argv){Verilated::commandArgs(argc,argv);assert(argc==2);std::string mode=argv[1];reset();
 if(mode=="normal"){
  for(unsigned id=0;id<20;id++){request(true,id);response(true,id);request(false,id);response(false,id);}
  request(true,16);request(false,17);reset(); // slave is reset too: discard outstanding replies
  request(true,16);response(true,16);request(false,17);response(false,17);
  puts("PASS: 20 IDs read/write ownership; coordinated outstanding read/write reset and fresh requests");return 0;
 }
 bool read=mode=="bad-r";assert(read||mode=="bad-b");request(read,16);response(read,17);
 puts("ERROR: unowned response was not detected");return 2;
}
