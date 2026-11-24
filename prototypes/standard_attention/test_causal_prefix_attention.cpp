// Compare full-grid and prefix-trimmed tasks through the same frozen real RTL.
#define main original_attention_fixture_main
#include "test_axi_control_attention.cpp"
#undef main
int main() {
 Bench b;b.reset();b.check(b.read(0)==0x53413031&&b.read(4)==1,"capability");
 struct Shape {unsigned qb,qe,kv;};
 const Shape cases[]={{0,16,64},{16,17,64},{3,19,64},{63,64,64},{0,3,0},{32,39,19}};
 unsigned pairs=0,fullTiles=0,prefixTiles=0;
 for(unsigned count:{1u,4u,8u})for(auto shape:cases) {
  std::vector<uint32_t> baseline;
  for(unsigned prefix=0;prefix<2;++prefix) {
   const unsigned length=prefix?std::min(shape.kv,std::min(shape.qe,shape.qb+16)):shape.kv;
   const unsigned blocks=std::max(1u,(length+15)/16);
   Tile query=make_tile(count,113);
   for(unsigned block=0;block<blocks;++block) {
    Tile t=make_tile(count,113+block);
    for(unsigned slice=0;slice<count;++slice) {
     auto &a=t.slices[slice];
     for(unsigned row=0;row<N;++row)for(unsigned f=0;f<N;++f)a.q[row][f]=query.slices[slice].q[row][f];
     for(unsigned row=0;row<N;++row)for(unsigned col=0;col<N;++col) {
      float v=0;for(int f=N-1;f>=0;--f)v=std::fma(a.q[row][f],a.k[col][f],v);
      a.partial[row][col]=bits(v);t.sums[row][col]=slice==0?v:std::fma(t.sums[row][col],1.f,v);
     }
    }
    b.submit(b.prepare(t,{shape.qb,shape.qe,block*16,length,true},block==0,block+1==blocks,count*16,block));b.finish();
   }
   if(prefix)prefixTiles+=blocks;else fullTiles+=blocks;
   std::vector<uint32_t> output;
   for(unsigned i=0;i<count*16*16;++i)output.push_back(b.mem.at(b.outputAddress+i*4));
   if(!prefix)baseline=output;
   else {b.check(output==baseline,"prefix/full RTL output bits differ");++pairs;}
  }
  std::printf("PASS prefix/full bits dim=%u qb=%u qe=%u kv=%u\n",count*16,shape.qb,shape.qe,shape.kv);
 }
 b.check(pairs==18&&b.jobs==36&&fullTiles==57&&prefixTiles==36,"comparison accounting");
 std::printf("PASS causal-prefix actual RTL pairs=%u final_jobs=%u full_tiles=%u prefix_tiles=%u mixed=%.9g abs=%.9g cycles=%u; simulation only, not board/model acceptance\n",pairs,b.jobs,fullTiles,prefixTiles,b.worstOutputScaled,b.worstOutputAbs,b.cycle);
 return 0;
}
