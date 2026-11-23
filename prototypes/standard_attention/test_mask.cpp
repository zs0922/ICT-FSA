#include "Vposition_mask.h"
#include <cstdint>
#include <cstdio>
#include <random>

int main() {
 Vposition_mask dut;
 uint64_t checks=0;
 auto check=[&](uint32_t q,uint32_t k,uint32_t n,bool c,bool valid) {
  dut.query_position=q; dut.key_base=k; dut.kv_length=n;
  dut.causal=c; dut.query_valid=valid; dut.eval();
  uint16_t expected=0;
  for(unsigned i=0;i<16;i++) {
   uint64_t pos=uint64_t(k)+i;
   if(valid && pos<n && (!c || pos<=q)) expected|=uint16_t(1u<<i);
  }
  checks++;
  if(dut.keep!=expected) {
   std::fprintf(stderr,"mask mismatch q=%u k=%u n=%u causal=%d valid=%d\n",q,k,n,c,valid);
   return false;
  }
  return true;
 };
 for(uint32_t n=0;n<=65;n++) for(uint32_t q=0;q<=65;q++)
  for(uint32_t k=0;k<=65;k++) for(int c=0;c<2;c++) for(int v=0;v<2;v++)
   if(!check(q,k,n,c,v)) return 1;
 std::mt19937 random(17);
 for(int i=0;i<10000;i++) {
  uint32_t q=random(),k=random(),n=random();
  if(!check(q,k,n,i%2,(i/2)%2)) return 1;
 }
 for(uint32_t off=0;off<32;off++)
  if(!check(UINT32_MAX,UINT32_MAX-off,UINT32_MAX,true,true)) return 1;
 std::printf("PASS: %llu position-mask vectors\n",(unsigned long long)checks);
}
