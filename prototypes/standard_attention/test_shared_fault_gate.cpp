#include "Vshared_autonomous_attention.h"
#include <cstdio>
#include <cstdlib>
int main(){
 Vshared_autonomous_attention d;unsigned checks=0;
 auto ck=[&](bool v,const char*s){if(!v){std::fprintf(stderr,"FAIL control-only shared fault gate: %s\n",s);std::exit(1);}checks++;};
 auto eval=[&](){d.clk=0;d.eval();};
 auto tick=[&](){eval();d.clk=1;d.eval();eval();};
 auto reset=[&](){d.reset=1;d.desc_valid=0;d.r_valid=0;d.request_enable=0;tick();tick();d.reset=0;eval();ck(!d.protocol_error&&d.desc_ready&&!d.busy,"reset");};
 reset();d.request_enable=1;eval();ck(d.tile_done,"normal inner completion suppressed");
 d.desc_valid=1;tick();ck(d.done_job_id==1,"normal descriptor admission suppressed");d.desc_valid=0;
 for(unsigned rid=0;rid<4;rid++){
  reset();d.request_enable=1;d.desc_valid=1;d.r_valid=1;d.r_id=rid;d.r_last=1;d.r_resp=0;eval();
  ck(d.r_ready,"unknown response must be consumed");
  ck(d.protocol_error&&d.busy&&!d.tile_done&&!d.desc_ready,"same-cycle fault did not suppress completion/admission");
  ck(d.done_job_id==0,"descriptor prematurely accepted");tick();
  ck(d.done_job_id==0,"faulting cycle admitted inner descriptor");
  d.r_valid=0;eval();for(unsigned i=0;i<5;i++){ck(d.protocol_error&&d.busy&&!d.tile_done&&!d.desc_ready,"sticky fault reopened publication");tick();ck(d.done_job_id==0,"sticky fault admitted descriptor");}
 }
 reset();d.request_enable=1;eval();ck(d.tile_done,"reset did not restore normal completion");
 std::printf("PASS: control-only shared wrapper fault gate checks=%u cases=4; normal completion/admission, unknown or unissued RID simultaneous inner_done/desc_valid, combinational suppression, sticky fault, reset recovery; stub core excludes arithmetic acceptance\n",checks);
}
