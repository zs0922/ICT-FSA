#include "VStoreTest.h"
#include "verilated.h"
#include <stdexcept>
#include <cstdio>
static void ck(bool b,const char*m){if(!b)throw std::runtime_error(m);}
static void tick(VStoreTest&d){d.clock=0;d.eval();d.clock=1;d.eval();d.clock=0;d.eval();}
int main(int argc,char**argv){
 Verilated::commandArgs(argc,argv);VStoreTest d;
 d.req_valid=0;d.awReady=0;d.wReady=0;d.bValid=0;d.releaseReady=0;d.reset=1;tick(d);tick(d);d.reset=0;tick(d);
 // Repeat without reset, including empty per-port partitions and pointer wraps.
 for(unsigned job=0;job<20;job++){
  unsigned n=job%5, aw=0,w=0,rd=0;
  ck(d.req_ready,"request not ready");d.req_valid=1;d.req_bits=n;tick(d);d.req_valid=0;
  for(unsigned c=0;c<120;c++){
   d.awReady=c>10 && c%3!=0;d.wReady=c>20 && c%4!=0;d.eval();
   aw+=d.awFire;w+=d.wFire;rd+=d.readFire;
   if(n)ck(d.busy&&!d.releaseValid,"completed before B response");
   tick(d);
  }
  ck(aw==n&&w==n*2&&rd==n*2,"wrong burst/read count or re-read after pointer wrap");
  for(unsigned b=0;b<n;b++){
   ck(!d.releaseValid,"early release before final B");d.bValid=1;tick(d);d.bValid=0;
   if(b+1<n){for(int i=0;i<7;i++){ck(d.busy&&!d.releaseValid,"early completion between B responses");tick(d);}}
  }
  ck(d.releaseValid&&d.busy,"missing completion after final B");
  for(int c=0;c<10;c++){ck(d.releaseValid&&d.busy,"completion lost under semaphore backpressure");tick(d);}
  d.releaseReady=1;tick(d);d.releaseReady=0;tick(d);ck(!d.busy,"failed to retire");
 }
 // Fill both slots; B responses may run ahead of semaphore retirement.
 d.awReady=1;d.wReady=1;unsigned aw=0,w=0,rd=0;
 for(unsigned n:{2u,3u}) {
  ck(d.req_ready,"second queue slot not ready");d.req_valid=1;d.req_bits=n;
  d.eval();aw+=d.awFire;w+=d.wFire;rd+=d.readFire;tick(d);d.req_valid=0;
 }
 for(int c=0;c<100;c++) {d.eval();aw+=d.awFire;w+=d.wFire;rd+=d.readFire;ck(!d.releaseValid,"two-entry premature release");tick(d);}
 ck(aw==5&&w==10&&rd==10,"two-entry duplicate/lost reads");
 for(unsigned i=0;i<5;i++) {d.bValid=1;tick(d);d.bValid=0;}
 ck(d.releaseValid&&d.busy,"head completion missing");d.releaseReady=1;tick(d);
 ck(d.releaseValid&&d.busy,"second completion missing");tick(d);d.releaseReady=0;tick(d);
 ck(!d.busy,"two-entry queue not empty");
 printf("PASS: 22 stores including two outstanding entries, zero/repeated bursts, AW/W stalls, delayed B, semaphore backpressure, pointer wrap\n");
}
