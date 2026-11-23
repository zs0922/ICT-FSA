#include "VResetWrangler.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
int main(int argc, char **argv) {
 Verilated::commandArgs(argc, argv); VResetWrangler d;
 unsigned checks=0, episodes=0, time=0, monitor=0;
 bool stop2=false;
 auto check=[&](bool ok,const char*why){++checks;if(!ok){std::fprintf(stderr,"FAIL at t=%u monitor=%u: %s\n",time,monitor,why);std::exit(1);}};
 auto held=[&](){return d.auto_out_0_reset && d.auto_out_1_reset && d.auto_out_2_reset;};
 auto step=[&](){
  bool old=d.auto_in_1_clock; ++time;
  d.auto_in_0_clock=(time/2)%2; d.auto_in_1_clock=(time/3)%2;
  d.auto_in_2_clock=stop2?0:(time/5)%2;
  if(!old && d.auto_in_1_clock) ++monitor;
  d.eval();
  check(d.auto_out_0_clock==d.auto_in_0_clock && d.auto_out_1_clock==d.auto_in_1_clock && d.auto_out_2_clock==d.auto_in_2_clock,"clock forwarding");
 };
 auto assert_cause=[&](unsigned cause){
  d.auto_in_0_reset=cause==0; d.auto_in_1_reset=cause==1; d.auto_in_2_reset=cause==2; d.eval();
  check(held(),"asynchronous assertion without advancing any clock");
 };
 auto release=[&](){d.auto_in_0_reset=0;d.auto_in_1_reset=0;d.auto_in_2_reset=0;d.eval();check(held(),"release requires clock edges");};
 auto qualify=[&](){
  unsigned begin=monitor; release();
  while(monitor-begin<=10020){step();if(monitor-begin<=10000)check(held(),"no early release before debounce interval");}
  check(!d.auto_out_0_reset && !d.auto_out_1_reset,"running domains release");
  check(bool(d.auto_out_2_reset)==stop2,"stopped destination remains reset");++episodes;
 };
 d.auto_in_0_clock=0;d.auto_in_1_clock=0;d.auto_in_2_clock=0;
 d.auto_in_0_reset=0;d.auto_in_1_reset=0;d.auto_in_2_reset=0;d.eval();
 for(unsigned cause=0;cause<3;cause++){assert_cause(cause);qualify();}
 // Interrupted qualification discards the old progress.
 assert_cause(0);release();unsigned begin=monitor;
 while(monitor-begin<5000){step();check(held(),"partial debounce");}
 assert_cause(1);qualify();
 // One remaining asserted cause must retain all downstream resets.
 d.auto_in_0_reset=1;d.auto_in_2_reset=1;d.eval();check(held(),"two causes asserted");
 d.auto_in_0_reset=0;
 begin=monitor;while(monitor-begin<10020){step();check(held(),"remaining cause blocks release");}
 qualify();
 // A stopped destination must assert immediately but release only on its edges.
 stop2=true;assert_cause(2);qualify();
 unsigned edges=0;bool prev=0;stop2=false;
 while(edges<3){step();if(!prev && d.auto_in_2_clock)++edges;prev=d.auto_in_2_clock;check(bool(d.auto_out_2_reset)==(edges<3),"three destination edges after stopped-clock recovery");}
 std::printf("PASS: generated ResetWrangler episodes=%u checks=%u; independent clocks, all causes, interrupted debounce, overlapping causes, stopped destination; digital only\n",episodes,checks);
 d.final();
}
