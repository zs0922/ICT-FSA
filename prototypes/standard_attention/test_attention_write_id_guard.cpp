#include "Vattention_write_id_guard.h"
#include <cstdio>
#include <cstdlib>
#include <cstdint>
struct Bench{
 Vattention_write_id_guard d;bool aw=false,last=false;unsigned checks=0,cycles=0,validB=0,badB=0;
 void ck(bool x,const char*s){checks++;if(!x){std::fprintf(stderr,"FAIL write ID guard %s cycle=%u\n",s,cycles);std::exit(1);}}
 void eval(){d.clk=0;d.eval();}
 void step(){eval();bool af=d.u_aw_valid&&d.m_aw_ready&&!d.reset,lf=d.u_w_valid&&d.m_w_ready&&d.u_w_last&&!d.reset;bool owned=(aw||af)&&(last||lf)&&d.m_b_id==0;
  ck(d.m_aw_valid==bool(d.u_aw_valid&&!d.reset)&&d.u_aw_ready==bool(d.m_aw_ready&&!d.reset),"AW handshake transparency");ck(d.m_aw_address==d.u_aw_address&&d.m_aw_len==d.u_aw_len&&d.m_aw_size==d.u_aw_size&&d.m_aw_burst==d.u_aw_burst&&d.m_aw_id==0,"AW payload/ID");
  ck(d.m_w_valid==bool(d.u_w_valid&&!d.reset)&&d.u_w_ready==bool(d.m_w_ready&&!d.reset),"W handshake transparency");for(unsigned i=0;i<8;i++)ck(d.m_w_data[i]==d.u_w_data[i],"W data");ck(d.m_w_strb==d.u_w_strb&&d.m_w_last==d.u_w_last,"W metadata");
  ck(d.u_b_valid==bool(!d.reset&&d.m_b_valid&&owned),"B incorrectly routed");ck(d.u_b_resp==d.m_b_resp,"B response changed");ck(d.m_b_ready==bool(!d.reset&&(owned?d.u_b_ready:1)),"B backpressure/isolation");ck(d.fault_now==bool(!d.reset&&d.m_b_valid&&d.m_b_ready&&!owned),"immediate B fault");
  aw|=af;last|=lf;if(d.m_b_valid&&d.m_b_ready&&!d.reset){if(owned){aw=last=false;validB++;}else badB++;}
  d.clk=1;d.eval();d.clk=0;d.eval();cycles++;
 }
 void reset(){ck(!aw&&!last&&!d.u_aw_valid&&!d.u_w_valid,"reset not quiescent");d.reset=1;d.m_b_valid=0;for(unsigned i=0;i<3;i++)step();d.reset=0;eval();ck(!d.protocol_error&&!d.busy,"reset recovery");}
 void setup(){d.u_aw_address=0x123400;d.u_aw_len=2;d.u_aw_size=5;d.u_aw_burst=1;d.u_w_strb=0xffffffff;for(unsigned i=0;i<8;i++)d.u_w_data[i]=0x87654320+i;d.u_b_ready=1;d.m_b_id=0;d.m_b_resp=0;d.m_aw_ready=d.m_w_ready=1;}
 void addr(){d.u_aw_valid=1;step();d.u_aw_valid=0;}
 void finalW(){d.u_w_valid=1;d.u_w_last=0;for(unsigned i=0;i<d.u_aw_len;i++)step();d.u_w_last=1;step();d.u_w_valid=d.u_w_last=0;}
 void response(unsigned id=0,unsigned resp=0){d.m_b_id=id;d.m_b_resp=resp;d.m_b_valid=1;step();d.m_b_valid=0;}
};
int main(){Bench b;b.setup();b.reset();
 for(unsigned order=0;order<3;order++)for(unsigned resp=0;resp<4;resp++){
  b.setup();if(order==0){b.addr();b.finalW();}else if(order==1){b.finalW();b.addr();}else{b.d.u_aw_valid=b.d.u_w_valid=b.d.u_w_last=1;b.step();b.d.u_aw_valid=b.d.u_w_valid=b.d.u_w_last=0;}
  b.d.m_b_valid=1;b.d.m_b_id=0;b.d.m_b_resp=resp;b.d.u_b_ready=0;for(unsigned i=0;i<7;i++){b.step();b.ck(b.d.u_b_valid&&!b.d.protocol_error,"held legitimate B");}b.d.u_b_ready=1;b.step();b.d.m_b_valid=0;b.eval();b.ck(!b.d.busy&&!b.d.protocol_error,"normal completion");
 }
 // AW and/or final W can coincide with B. Ownership includes these handshakes.
 for(unsigned which=0;which<3;which++){b.setup();b.d.u_aw_len=0;if(which==0)b.addr();else if(which==1)b.finalW();b.d.u_aw_valid=which!=0;b.d.u_w_valid=b.d.u_w_last=which!=1;b.d.m_b_valid=1;b.d.m_b_id=0;b.step();b.d.u_aw_valid=b.d.u_w_valid=b.d.u_w_last=b.d.m_b_valid=0;b.eval();b.ck(!b.d.protocol_error&&!b.d.busy,"zero latency B");}
 // Unknown BID is isolated even when the real transaction is waiting; it must
 // not release ownership or turn into an upstream success.
 for(unsigned id=1;id<4;id++){b.setup();b.addr();b.finalW();b.response(id);b.ck(b.d.protocol_error&&b.aw&&b.last,"unknown BID retired owner");b.response(0);b.reset();}
 // Premature B before AW, before WLAST, and before either is quarantined.
 for(unsigned phase=0;phase<3;phase++){b.setup();if(phase==0)b.addr();if(phase==1)b.finalW();b.response();b.ck(b.d.protocol_error,"unsolicited B not faulted");if(phase!=0)b.addr();if(phase!=1)b.finalW();b.response();b.reset();}
 // W can start before AW and pause between data beats. Such a gap is not
 // quiescence, even though neither AW nor WLAST has yet been accepted.
 b.setup();b.d.u_aw_len=1;b.d.u_w_valid=1;b.d.u_w_last=0;b.step();b.d.u_w_valid=0;b.eval();b.ck(b.d.busy,"partial W gap lost busy");for(unsigned i=0;i<4;i++){b.step();b.ck(b.d.busy,"partial W ownership lost");}b.addr();b.d.u_w_valid=b.d.u_w_last=1;b.step();b.d.u_w_valid=b.d.u_w_last=0;b.response();b.reset();
 // A fault must not retract already presented AW/W under independent stalls.
 b.setup();b.d.m_aw_ready=b.d.m_w_ready=0;b.d.u_aw_valid=b.d.u_w_valid=b.d.u_w_last=1;b.response(3);for(unsigned i=0;i<10;i++){b.step();b.ck(b.d.m_aw_valid&&b.d.m_w_valid&&b.d.protocol_error,"fault cancelled offered write");}b.d.m_w_ready=1;b.step();b.d.u_w_valid=b.d.u_w_last=0;b.d.m_aw_ready=1;b.step();b.d.u_aw_valid=0;b.response();b.reset();
 std::printf("PASS: write ID guard checks=%u cycles=%u legitimate_B=%u quarantined_B=%u; W-before-AW, same-cycle AW/WLAST/B, response backpressure, BID ownership, fault drain; no arithmetic or production interconnect claim\n",b.checks,b.cycles,b.validB,b.badB);
}
