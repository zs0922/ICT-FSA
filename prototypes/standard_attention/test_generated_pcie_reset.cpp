#include "VHBMPLLResetControl.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
int main(int argc,char**argv) {
 Verilated::commandArgs(argc,argv); VHBMPLLResetControl d;
 unsigned checks=0,episodes=0;
 auto check=[&](bool ok,const char*why){++checks;if(!ok){std::fprintf(stderr,"FAIL: %s\n",why);std::exit(1);}};
 auto tick=[&](){d.io_monitorClock=0;d.eval();d.io_monitorClock=1;d.eval();d.io_monitorClock=0;d.eval();};
 auto asserted=[&](bool external){d.io_monitorClock=0;d.io_rawPllReset=!external;d.io_externalReset=external;d.eval();check(!d.io_pcieResetN,"reset assertion with clock stopped");for(int i=0;i<5;i++){d.eval();check(!d.io_pcieResetN,"stopped clock reset hold");}};
 auto qualify=[&](){d.io_rawPllReset=0;d.io_externalReset=0;d.eval();check(!d.io_pcieResetN,"release without clock edge");
  for(unsigned edge=1;edge<=10003;edge++){tick();check(bool(d.io_pcieResetN)==(edge==10003),"three sync edges plus 10000 qualification edges");}
  for(unsigned edge=0;edge<20;edge++){tick();check(d.io_pcieResetN,"released state must remain high");}++episodes;};
 d.io_monitorClock=0;d.io_rawPllReset=0;d.io_externalReset=0;d.eval();
 asserted(false);qualify();
 asserted(true);qualify();
 // Reset during qualification must discard progress, not resume the old count.
 asserted(false);d.io_rawPllReset=0;d.eval();for(unsigned i=0;i<5003;i++){tick();check(!d.io_pcieResetN,"partial qualification");}
 asserted(true);qualify();
 // Simultaneous reset causes: deasserting only one cause cannot release.
 d.io_rawPllReset=1;d.io_externalReset=1;d.eval();check(!d.io_pcieResetN,"both causes");
 d.io_rawPllReset=0;for(unsigned i=0;i<10010;i++){tick();check(!d.io_pcieResetN,"remaining external cause");}
 qualify();
 std::printf("PASS: generated PCIe reset qualification episodes=%u checks=%u; 3+10000 edges, stopped-clock assertion, interrupted qualification, overlapping causes; digital only\n",episodes,checks);
 d.final();
}
