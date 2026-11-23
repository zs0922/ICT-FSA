#include "Vnormalize.h"
#include "verilated.h"
#include <cmath>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <stdexcept>
#include <random>
#include <algorithm>
#ifndef FSA_RECIPROCAL_FMA_STAGES
#define FSA_RECIPROCAL_FMA_STAGES 0
#endif
constexpr unsigned reciprocalCycles=19*(FSA_RECIPROCAL_FMA_STAGES+1);
constexpr unsigned reciprocalBound=16*reciprocalCycles+32;
Vnormalize d; uint64_t cycles=0,words=0; double maxerr=0; unsigned failures=0;
uint32_t bits(float x){uint32_t y;memcpy(&y,&x,4);return y;}
float fp(uint32_t x){float y;memcpy(&y,&x,4);return y;}
void req(bool b,const char*s){if(!b)throw std::runtime_error(s);}
void tick(){d.clk=0;d.eval();d.clk=1;d.eval();d.clk=0;d.eval();++cycles;}
void reset(){d.begin_valid=0;d.in_valid=0;d.out_ready=0;d.reset=1;tick();tick();d.reset=0;tick();req(d.begin_ready&&!d.protocol_error,"reset");}
float nr(float x){int e;float m=std::frexp(x,&e)*2;--e;
#ifdef LEGACY_SEED
float r=1;
#else
float r=.75f;
#endif
for(int j=0;j<9;++j){float p=std::fma(-m,r,2.f);r=std::fma(r,p,0.f);}return std::ldexp(r,-e);}
void begin(unsigned dim,uint16_t rows,float*den){d.value_dim=dim;d.row_valid=rows;for(int l=0;l<16;++l)d.denominator[l]=bits(den[l]);d.begin_valid=1;d.eval();req(d.begin_ready,"begin ready");tick();d.begin_valid=0;}
void ready(){for(int t=0;!d.in_ready&&t<reciprocalBound;++t)tick();req(d.in_ready,"reciprocal did not finish");}
int main(int argc,char**argv){Verilated::commandArgs(argc,argv);try{
std::mt19937 rng(117);reset();
for(unsigned n=0;n<120;++n){unsigned dim=(n%3==0?16:n%3==1?64:128);uint16_t rows=n%11==0?0:n%5==0?0x5555:0xffff;float den[16];
for(int l=0;l<16;++l){float vals[]={1.f,2.f,std::nextafter(2.f,0.f),1.999f,1024.f,16384.f,1.5f,1.25f};den[l]=rows>>l&1?(n<8?vals[n]:1.f+float(rng()%1000000)/32.f):0;}
begin(dim,rows,den); // mutate live descriptor while reciprocal runs
for(int l=0;l<16;++l)d.denominator[l]=bits(77.f);d.row_valid=0;d.value_dim=16;
ready();unsigned sent=0,received=0;bool stalled=false;uint32_t held[16]={};unsigned held_index=0;
for(unsigned guard=0;received<dim && guard<3000;++guard){
d.in_valid=sent<dim && rng()%4!=0;d.in_index=sent;
for(int l=0;l<16;++l){float numerator=(float(int((sent*37+l*13+n)%201)-100)/16.f);d.numerator[l]=bits(numerator);}
d.out_ready=(received==dim-1 && guard%17<10)?0:rng()%3!=0;d.eval();
if(stalled){req(d.out_valid&&d.out_index==held_index,"stalled valid/index");for(int l=0;l<16;++l)req(d.out_bits[l]==held[l],"stalled bits");}
if(d.out_valid){req(d.out_index==received,"order");for(int l=0;l<16;++l){float v=float(int((received*37+l*13+n)%201)-100)/16.f;float expect=rows>>l&1?v/den[l]:0;float oracle=rows>>l&1?std::fma(v,nr(den[l]),0.f):0;float actual=fp(d.out_bits[l]);
req(std::abs(double(actual)-oracle)<=5e-7*std::max(1.,std::abs(double(oracle))),"NR oracle mismatch");double err=std::abs(double(actual)-expect)/std::max(1e-6,std::abs(double(expect)));maxerr=std::max(maxerr,err);if(err>5e-6)++failures;}
}
if(d.out_valid&&!d.out_ready){held_index=d.out_index;for(int l=0;l<16;++l)held[l]=d.out_bits[l];stalled=true;}else stalled=false;
bool read=d.out_valid&&d.out_ready;bool write=d.in_valid&&d.in_ready;
if(read){++received;words+=16;}if(write)++sent;
if(received<dim)req(d.busy&&!d.begin_ready,"busy through pending result");tick();req(!d.protocol_error,"unexpected fault");
if(received==dim)req(d.done&&!d.busy,"last handshake completes");
}
req(sent==dim&&received==dim,"all features");d.in_valid=0;tick();req(!d.done,"done pulse");
}
#ifndef LEGACY_SEED
req(failures==0,"division tolerance exceeded");
#else
req(failures>0,"expected legacy near2 failure absent");
#endif
// Invalid dimensions, denominator special/sign/zero/subnormal, invalid empty row.
unsigned rejects=0;for(int n=0;n<9;++n){reset();float den[16];for(auto&v:den)v=1;
uint16_t rows=0xffff;unsigned dim=16;
if(n==0)dim=32;if(n==1)den[0]=0;if(n==2)den[0]=-1;if(n==3)den[0]=.5f;if(n==4)den[0]=INFINITY;if(n==5)den[0]=NAN;if(n==6)den[0]=fp(1);if(n==7)rows=0xfffe;if(n==8)den[0]=fp(0x7f7fffff);
begin(dim,rows,den);for(int t=0;t<400&&!d.protocol_error;++t)tick();req(d.protocol_error&&!d.begin_ready&&!d.out_valid,"invalid denominator");++rejects;}
for(int n=0;n<5;++n){reset();float den[16];for(auto&v:den)v=1;begin(16,0xffff,den);ready();d.in_valid=1;d.in_index=n==0?1:0;for(int l=0;l<16;++l)d.numerator[l]=bits(1.f);if(n==1)d.numerator[0]=0x7f800000;if(n==2)d.numerator[0]=0x7fc00000;if(n==3)d.numerator[0]=1;if(n==4){d.numerator[0]=0x00800000;} // exact minimum normal allowed at denom1
 tick();if(n<4){req(d.protocol_error&&!d.out_valid,"invalid numerator/index");++rejects;}else req(!d.protocol_error,"minimum normal exact");}
// Reject multiplication underflow rather than silently accepting EasyFloat FTZ.
reset();{float den[16];for(auto&v:den)v=2;begin(16,0xffff,den);ready();d.in_valid=1;d.in_index=0;for(int l=0;l<16;++l)d.numerator[l]=bits(1.f);d.numerator[0]=0x00800000;tick();for(unsigned t=0;t<10&&!d.protocol_error;++t)tick();req(d.protocol_error&&!d.out_valid,"underflow must fail closed");++rejects;}
// Reset reciprocal midway and output stall; next transaction must have no stale valid.
for(int phase=0;phase<2;++phase){reset();float den[16];for(auto&v:den)v=1.5f;begin(16,0xffff,den);if(phase){ready();d.in_valid=1;d.in_index=0;for(int l=0;l<16;++l)d.numerator[l]=bits(1.f);tick();d.in_valid=0;for(unsigned t=0;t<10&&!d.out_valid;++t)tick();req(d.out_valid,"output pending reset");}else for(int i=0;i<7;++i)tick();reset();for(int i=0;i<400;++i){tick();req(!d.out_valid&&!d.done&&!d.protocol_error,"stale after reset");}}
// Abort every arithmetic age in both the first and final reciprocal lane.
// Restart with a different denominator and verify all outputs, including stalls.
unsigned aborts=0;
for(unsigned last:{0u,15u})for(unsigned age=0;age<reciprocalCycles;++age){
 reset();float den[16];for(auto&v:den)v=1.5f;begin(16,0xffff,den);
 for(unsigned t=0;t<last*reciprocalCycles+age;++t)tick();
 reset();for(unsigned t=0;t<reciprocalBound;++t){tick();req(!d.out_valid&&!d.done&&!d.protocol_error,"aborted reciprocal leaked");}
 for(auto&v:den)v=2.f;begin(16,0xffff,den);ready();
 d.out_ready=0;
 for(unsigned f=0;f<16;++f){
  d.in_valid=1;d.in_index=f;for(unsigned l=0;l<16;++l)d.numerator[l]=bits(1.f);
  d.eval();req(d.in_ready,"restart ready");tick();d.in_valid=0;for(unsigned t=0;t<10&&!d.out_valid;++t)tick();
  for(unsigned stall=0;stall<3;++stall){req(d.out_valid&&d.out_index==f,"restart stalled result");for(unsigned l=0;l<16;++l)req(d.out_bits[l]==bits(.5f),"restart stale arithmetic");tick();}
  d.out_ready=1;tick();d.out_ready=0;
 }
 req(d.done&&!d.busy,"restart completes");++aborts;
}
#ifdef FSA_NORMALIZE_PRODUCT_PIPELINE
// Reset at operand capture, either internal FMA stage, held result, and publication.
for(unsigned age=0;age<5;++age){
 reset();float den[16];for(auto&v:den)v=1.5f;begin(16,0xffff,den);ready();
 d.in_valid=1;d.in_index=0;for(unsigned l=0;l<16;++l)d.numerator[l]=bits(3.f);
 tick();d.in_valid=0;for(unsigned t=0;t<age;++t)tick();reset();
 for(unsigned t=0;t<10;++t){tick();req(!d.out_valid&&!d.done,"aborted product leaked");}
 for(auto&v:den)v=2.f;begin(16,0xffff,den);ready();
 for(unsigned f=0;f<16;++f){
  d.in_valid=1;d.in_index=f;for(unsigned l=0;l<16;++l)d.numerator[l]=bits(1.f);
  d.eval();req(d.in_ready,"product restart ready");tick();d.in_valid=0;
  // Inputs may change immediately after acceptance.
  for(unsigned l=0;l<16;++l)d.numerator[l]=bits(99.f);
  for(unsigned t=0;t<10&&!d.out_valid;++t)tick();
  req(d.out_valid&&d.out_index==f,"product restart output");
  for(unsigned l=0;l<16;++l)req(d.out_bits[l]==bits(.5f),"product restart stale result");
  d.out_ready=1;tick();d.out_ready=0;
 }
 req(d.done&&!d.busy,"product restart completion");
}
std::cout<<"PASS: 5 product boundary reset/restarts and input mutation\n";
#endif
std::cout<<"PASS: reciprocal reset/restarts="<<aborts<<" fma_stages="<<FSA_RECIPROCAL_FMA_STAGES<<"\n";
std::cout<<"PASS: 120 normalization transactions words="<<words<<" rejected="<<rejects<<" max_scaled_error="<<maxerr<<" division_tolerance_failures="<<failures<<" cycles="<<cycles<<"\n";
return 0;}catch(const std::exception&e){std::cerr<<"FAIL cycle "<<cycles<<": "<<e.what()<<"\n";return 1;}}
