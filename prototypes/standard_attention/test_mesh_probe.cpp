#include "VMeshProbe.h"
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cmath>
#include <array>
constexpr unsigned N=MESH_SIZE;
void fail(const char* message,unsigned cycle,unsigned lane=0,unsigned key=0){std::fprintf(stderr,"FAIL %s cycle=%u lane=%u key=%u\n",message,cycle,lane,key);std::exit(1);}
uint32_t bits(float x){uint32_t u;std::memcpy(&u,&x,4);return u;}
// Small signed integers and exact 1+2^-10 are representable in binary16.
uint16_t half(float x){if(x==0)return 0;uint32_t u=bits(x);return ((u>>16)&0x8000)|((((u>>23)&255)-112)<<10)|((u>>13)&1023);}
void drive(VMeshProbe& d,unsigned r,unsigned ctrl,uint16_t data){
#define INPUT(i) case i:d.io_pe_ctrl_##i=ctrl;d.io_pe_data_##i=data;break;
 switch(r){INPUT(0) INPUT(1) INPUT(2) INPUT(3)
#if MESH_SIZE==16
 INPUT(4) INPUT(5) INPUT(6) INPUT(7) INPUT(8) INPUT(9) INPUT(10) INPUT(11) INPUT(12) INPUT(13) INPUT(14) INPUT(15)
#endif
 default:std::abort();}
#undef INPUT
}
uint32_t output(VMeshProbe& d,unsigned c,bool aligned){
#define OUTPUT(i) case i:return aligned?d.io_aligned_bits_##i:d.io_score_bits_##i;
 switch(c){OUTPUT(0) OUTPUT(1) OUTPUT(2) OUTPUT(3)
#if MESH_SIZE==16
 OUTPUT(4) OUTPUT(5) OUTPUT(6) OUTPUT(7) OUTPUT(8) OUTPUT(9) OUTPUT(10) OUTPUT(11) OUTPUT(12) OUTPUT(13) OUTPUT(14) OUTPUT(15)
#endif
 default:std::abort();}
#undef OUTPUT
}
int main(){
 VMeshProbe d;unsigned cycle=0,checks=0,precisionChecks=0;
 auto tick=[&](){d.clock=1;d.eval();d.clock=0;d.eval();cycle++;};
 auto idle=[&](){d.io_pe_valid=0;for(unsigned r=0;r<N;r++)drive(d,r,0,0);};
 d.clock=0;d.reset=1;idle();for(unsigned i=0;i<4;i++)tick();d.reset=0;
 // Mesh control links are intentionally unreset: drain before checking valid.
 for(unsigned i=0;i<6*N;i++){idle();tick();}
 for(unsigned trial=0;trial<6;trial++){
  if(trial==3){
   // Reset across already used mesh, then flush the deliberately unreset links.
   d.reset=1;idle();for(unsigned i=0;i<4;i++)tick();d.reset=0;
   for(unsigned i=0;i<6*N;i++){idle();tick();}
  }
  float q[N][N],k[N][N];uint32_t expected[N][N];
  for(unsigned c=0;c<N;c++)for(unsigned r=0;r<N;r++){
   q[c][r]=float(int((c*3+r*5+trial)%9)-4);
   k[c][r]=float(int((c*7+r*2+trial*3)%11)-5);
   if(trial%2 && c==0){q[c][r]=r==0?1.0009765625f:0;k[c][r]=r==0?1.0009765625f:0;}
  }
  for(unsigned c=0;c<N;c++)for(unsigned j=0;j<N;j++){
   float sum=0;for(int r=N-1;r>=0;r--)sum=std::fma(q[c][r],k[j][r],sum);
   expected[c][j]=bits(sum);
  }
  const unsigned start=cycle, Kbase=start+2*N+4;
  const unsigned end=Kbase+5*N+8;
  unsigned rawCount=0,alignCount=0;
  for(;cycle<end;){
   idle();
   if(cycle<start+N){d.io_pe_valid=(1u<<N)-1;for(unsigned r=0;r<N;r++)drive(d,r,1u<<6,half(q[N-1-(cycle-start)][r]));}
   for(unsigned r=0;r<N;r++){
    unsigned rowBase=Kbase+2*(N-1-r);
    if(cycle>=rowBase && cycle<rowBase+N){d.io_pe_valid|=1u<<r;drive(d,r,(1u<<8)|(1u<<4),half(k[cycle-rowBase][r]));}
   }
   d.eval();
   for(unsigned c=0;c<N;c++)for(unsigned a=0;a<2;a++){
    unsigned first=Kbase+2*N+(a?N-1:c);
    bool valid=cycle>=first && cycle<first+N;
    unsigned observed=a?d.io_aligned_valid:d.io_score_valid;
    if(bool(observed&(1u<<c))!=valid)fail(a?"aligned valid timing":"raw valid timing",cycle,c);
    if(valid){unsigned j=cycle-first;if(output(d,c,a)!=expected[c][j]){
     std::fprintf(stderr,"expected=%08x got=%08x\n",expected[c][j],output(d,c,a));fail(a?"aligned numerical mapping":"raw numerical mapping",cycle,c,j);}
     checks++;if(a)alignCount++;else rawCount++;
     if(trial%2 && c==0 && j==0){if(output(d,c,a)!=0x3f804008u)fail("FP32 precision lost through FP16",cycle,c,j);precisionChecks++;}
    }
   }
   tick();
  }
  std::printf("slice=%u mesh=%u Kbase=%u raw_first=%u aligned_first=%u words=%u/%u\n",trial,N,Kbase,Kbase+2*N,Kbase+3*N-1,rawCount,alignCount);
 }
 std::printf("PASS: mesh%u real PE latency=1, %u raw/aligned score comparisons, %u FP32 precision checks, %u cycles; six slices, two continuous groups with reset/drain between\n",N,checks,precisionChecks,cycle);
}
