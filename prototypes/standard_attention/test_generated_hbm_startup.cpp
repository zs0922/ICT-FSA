#include "VHBMStartupControl.h"
#include "verilated.h"
#include <cassert>
#include <cstdio>
int main(int argc,char**argv){Verilated::commandArgs(argc,argv);unsigned checks=0,scenarios=0;
 for(unsigned ah:{2u,3u,5u})for(unsigned ph:{2u,3u,7u})for(unsigned phase=0;phase<3;phase++){
 VHBMStartupControl d;unsigned t=0,apbedges=0,axiedges=0;
 bool apbrun=true,axirun=true;
 auto tick=[&](){
  bool olda=d.io_axiClock,oldp=d.io_apbClock,oldpn=d.io_apbResetN;
  if(axirun&&t%ah==0)d.io_axiClock=!d.io_axiClock;
  if(apbrun&&(t+phase)%ph==0)d.io_apbClock=!d.io_apbClock;
  bool pr=!oldp&&d.io_apbClock,ar=!olda&&d.io_axiClock;
  if(d.io_reset){apbedges=axiedges=0;}else{if(pr)apbedges++;if(!oldpn)axiedges=0;else if(ar)axiedges++;}
  d.eval();checks++;
  if(d.io_reset)assert(!d.io_apbResetN&&!d.io_axiResetN&&!d.io_trafficReady);
  if(d.io_apbResetN)assert(apbedges>=3);
  if(d.io_axiResetN)assert(oldpn&&axiedges>=3);
  if(d.io_trafficReady)assert(d.io_apbResetN&&d.io_axiResetN);
  t++;
 };
 auto wait=[&](unsigned n){while(n--)tick();};
 d.io_reset=1;d.io_apbComplete=0;wait(20);
 // No APB clock: AXI alone must not release the downstream interface.
 apbrun=false;d.io_reset=0;wait(100);assert(!d.io_axiResetN&&!d.io_trafficReady);
 apbrun=true;wait(200);assert(d.io_apbResetN&&d.io_axiResetN&&!d.io_trafficReady);
 d.io_apbComplete=1;wait(200);assert(d.io_trafficReady);
 d.io_apbComplete=0;wait(200);assert(!d.io_trafficReady);
 d.io_apbComplete=1;wait(200);assert(!d.io_trafficReady); // sticky fail-stop
 // Cold reset assertion must work with both clocks stopped.
 apbrun=axirun=false;d.io_reset=1;wait(5);assert(!d.io_apbResetN&&!d.io_axiResetN&&!d.io_trafficReady);
 d.io_apbComplete=0;apbrun=axirun=true;wait(20);d.io_reset=0;wait(200);
 d.io_apbComplete=1;wait(200);assert(d.io_trafficReady);scenarios++;
 }
 printf("PASS: generated HBMStartupControl scenarios=%u checks=%u; stopped APB, release-edge ordering, completion loss fail-stop, no warm reopen, stopped-clock cold reset, cold recovery\n",scenarios,checks);
}
