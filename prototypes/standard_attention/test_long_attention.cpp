// Reuse the actual AXI bus, arithmetic oracle and descriptor driver without
// modifying the fixture used by already-running frozen regressions.
#define main short_attention_fixture_main
#include "test_axi_control_attention.cpp"
#undef main
int main() {
 Bench b;b.reset();b.check(b.read(0)==0x53413031&&b.read(4)==1,"capability");
 for(unsigned decode=0;decode<2;++decode) {
  Tile query=make_tile(8,113);
  for(unsigned block=0;block<64;++block) {
   Tile t=make_tile(8,113+block);
   // All K blocks in one task must see the exact same query operands.
   for(unsigned s=0;s<8;++s) {
    auto&a=t.slices[s];
    for(unsigned l=0;l<N;++l)for(unsigned f=0;f<N;++f)a.q[l][f]=query.slices[s].q[l][f];
    for(unsigned l=0;l<N;++l)for(unsigned k=0;k<N;++k){
     float v=0;for(int f=N-1;f>=0;--f)v=std::fma(a.q[l][f],a.k[k][f],v);
     a.partial[l][k]=bits(v);t.sums[l][k]=s==0?v:std::fma(t.sums[l][k],1.f,v);
    }
   }
   Desc p{decode?1023u:1008u,1024,block*16,1024,true};
   b.submit(b.prepare(t,p,block==0,block==63,128,block));b.finish();
   std::printf("PASS: long attention mode=%s kv_block=%u completed mixed=%.9g\n",decode?"decode":"prefill-tail",block,b.worstOutputScaled);
  }
 }
 b.check(b.tiles==128&&b.jobs==2,"long task accounting");
 std::printf("PASS: two causal d128 tasks across 1024 KV tokens; 128 tiles, 2 final writes, mixed=%.9g abs=%.9g cycles=%u; simulated RTL, not model/board inference\n",b.worstOutputScaled,b.worstOutputAbs,b.cycle);
 return 0;
}
