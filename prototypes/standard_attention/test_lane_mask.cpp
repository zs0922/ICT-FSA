#include "Vscore_lane_mask.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
int main(){
 Vscore_lane_mask d;unsigned count=0;std::mt19937 rng(12);
 auto check=[&](uint32_t qb,uint32_t kp,uint32_t qn,uint32_t kn,bool causal){
  d.query_base=qb;d.key_position=kp;d.query_end=qn;d.kv_length=kn;d.causal=causal;d.eval();
  uint16_t want=0;
  for(unsigned lane=0;lane<16;lane++){
   uint64_t q=uint64_t(qb)+lane;
   if(q<qn && kp<kn && (!causal || kp<=q))want|=uint16_t(1u<<lane);
  }
  if(d.keep!=want){std::fprintf(stderr,"FAIL query/key lane mask\n");std::exit(1);}count++;
 };
 for(unsigned qn=0;qn<=33;qn++)for(unsigned kn=0;kn<=33;kn++)
  for(unsigned qb=0;qb<=32;qb+=16)for(unsigned kp=0;kp<=33;kp++)
   for(unsigned c=0;c<2;c++)check(qb,kp,qn,kn,c);
 // Absolute position lengths: Qlen=1 decode at position64 => query_base64,
 // query_end65, KVlength65. Only lane0 is valid and all previous keys visible.
 for(unsigned k=0;k<66;k++)check(64,k,65,65,true);
 for(unsigned i=0;i<10000;i++)check(rng(),rng(),rng(),rng(),i%2);
 for(unsigned off=0;off<32;off++)check(UINT32_MAX-off,UINT32_MAX-1,UINT32_MAX,UINT32_MAX,true);
 std::printf("PASS: %u query-lane mask vectors\n",count);
}
