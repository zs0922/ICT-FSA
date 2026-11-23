#include "Vpv_accumulate.h"
#include <array>
#include <vector>
#include <cmath>
#include <cfenv>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
static uint32_t bits(float x){uint32_t b;std::memcpy(&b,&x,4);return b;}
static float val(uint32_t b){float x;std::memcpy(&x,&b,4);return x;}
static void ck(bool x,const char*m){if(!x){std::fprintf(stderr,"FAIL: %s\n",m);std::exit(1);}}
// Independent IEEE FMA followed by explicit result-only signed FTZ.
static float ftz_fma(float a,float b,float c){float x=std::fma(a,b,c);return std::fpclassify(x)==FP_SUBNORMAL?std::copysign(0.0f,x):x;}
using Row=std::array<uint32_t,16>;
struct Tile{unsigned dim=16;bool fresh=false;Row alpha{};uint16_t valid=0xffff;std::array<Row,16>w{};std::array<uint16_t,16>keep{};std::vector<Row>v;};
int main(){
 static_assert(sizeof(float)==4&&std::numeric_limits<float>::is_iec559,"binary32 host required");ck(std::fegetround()==FE_TONEAREST,"RNE required");
 Vpv_accumulate d;std::mt19937 rng(0x50760);unsigned cycles=0,tiles=0,words=0,stalls=0,rejects=0,resets=0;
 std::vector<Row>hist;unsigned histdim=0;
 auto eval=[&](){d.clk=0;d.eval();};auto tick=[&](){d.clk=1;d.eval();cycles++;d.clk=0;d.eval();};
 auto reset=[&](){d.reset=1;d.begin_valid=0;d.weight_valid=0;d.value_valid=0;d.out_ready=0;tick();tick();d.reset=0;eval();ck(!d.protocol_error&&!d.out_valid&&d.begin_ready,"reset flush");hist.clear();histdim=0;resets++;};
 auto begin=[&](const Tile&t){d.begin_valid=1;d.value_dim=t.dim;d.fresh=t.fresh;d.row_valid=t.valid;for(unsigned l=0;l<16;l++)d.alpha_bits[l]=t.alpha[l];eval();ck(d.begin_ready,"begin not ready");tick();d.begin_valid=0;};
 auto fixture=[&](unsigned dim,unsigned n,bool fresh){Tile t;t.dim=dim;t.fresh=fresh;t.v.resize(dim);t.valid=0x7fff;for(unsigned l=0;l<16;l++)t.alpha[l]=bits(fresh||l==15?0.0f:float((n+l)%5)*0.25f);
  for(unsigned k=0;k<16;k++)for(unsigned l=0;l<16;l++){bool keep=l!=15&&(k+l+n)%5!=0;if(keep)t.keep[k]|=1u<<l;t.w[k][l]=bits(keep?float(1+(k*7+l*3+n)%8)/8.0f:0.0f);}
  for(unsigned f=0;f<dim;f++)for(unsigned k=0;k<16;k++)t.v[f][k]=bits(float(int((f*3+k*5+n)%29)-14)/4.0f);
  return t;};
 auto run=[&](const Tile&t){std::vector<Row>expected(t.dim);ck(t.fresh||histdim==t.dim,"oracle history dimension");for(unsigned f=0;f<t.dim;f++)for(unsigned l=0;l<16;l++){bool active=t.valid&(1u<<l);float acc=0.0f;if(active&&!t.fresh&&(t.alpha[l]&0x7fffffffu))acc=ftz_fma(val(hist[f][l]),val(t.alpha[l]),0.0f);for(unsigned k=0;k<16;k++){bool keep=active&&(t.keep[k]&(1u<<l));acc=ftz_fma(keep?val(t.w[k][l]):0.0f,keep?val(t.v[f][k]):0.0f,acc);}expected[f][l]=bits(acc);}
  begin(t);unsigned sentw=0,sentv=0,got=0;bool done=false,held=false;Row heldbits{};unsigned heldindex=0,first_stall=0,last_stall=0;
  for(unsigned c=0;c<200000&&!done;c++){
   d.value_dim=3;d.fresh=!t.fresh;d.row_valid=0;for(unsigned l=0;l<16;l++)d.alpha_bits[l]=0x7fc00001;
   d.begin_valid=1;d.weight_valid=sentw<16&&rng()%4!=0;d.weight_index=sentw&15;d.weight_keep=sentw<16?t.keep[sentw]:0;
   for(unsigned l=0;l<16;l++)d.weight_bits[l]=sentw<16?t.w[sentw][l]:0;
   d.value_valid=sentw==16&&sentv<t.dim&&rng()%4!=0;d.value_index=sentv;for(unsigned k=0;k<16;k++)d.value_bits[k]=sentv<t.dim?t.v[sentv][k]:0;
   d.out_ready=rng()%3!=0;eval();if(d.out_valid&&got==0&&first_stall++<9)d.out_ready=0;if(d.out_valid&&got==t.dim-1&&last_stall++<13)d.out_ready=0;eval();
   ck(!d.protocol_error,"legal PV tile fault");if(!d.tile_done)ck(!d.begin_ready,"new task accepted before final output");
   if(held){ck(d.out_valid&&d.out_index==heldindex,"stalled index/valid changed");for(unsigned l=0;l<16;l++)ck(d.out_bits[l]==heldbits[l],"stalled bits changed");stalls++;}
   if(d.out_valid){ck(sentw==16&&sentv==t.dim&&got<t.dim,"premature/extra output");ck(d.out_index==got,"feature index/order");for(unsigned l=0;l<16;l++){uint32_t a=d.out_bits[l],e=expected[got][l];if(a!=e){std::fprintf(stderr,"tile %u feature %u lane %u actual %08x expected %08x\n",tiles,got,l,a,e);ck(false,"PV FP32 recurrence/order");}}}
   held=d.out_valid&&!d.out_ready;heldindex=d.out_index;for(unsigned l=0;l<16;l++)heldbits[l]=d.out_bits[l];
   bool iw=d.weight_valid&&d.weight_ready,iv=d.value_valid&&d.value_ready,oo=d.out_valid&&d.out_ready;
   if(d.tile_done){ck(got==t.dim,"early tile_done");done=true;d.begin_valid=0;}
   tick();if(iw)sentw++;if(iv)sentv++;if(oo){got++;words+=16;}
  }
  d.begin_valid=0;d.weight_valid=0;d.value_valid=0;eval();ck(done&&got==t.dim,"PV tile timeout");hist=expected;histdim=t.dim;tiles++;
 };
 auto fault=[&](){eval();ck(d.protocol_error,"invalid transaction not rejected");for(unsigned c=0;c<5;c++){d.begin_valid=1;d.weight_valid=1;d.value_valid=1;d.out_ready=1;eval();ck(!d.begin_ready&&!d.weight_ready&&!d.value_ready&&!d.out_valid,"fault not closed");tick();}rejects++;reset();};
 auto sendw=[&](const Tile&t,unsigned n){for(unsigned k=0;k<n;k++){d.weight_valid=1;d.weight_index=k;d.weight_keep=t.keep[k];for(unsigned l=0;l<16;l++)d.weight_bits[l]=t.w[k][l];eval();ck(d.weight_ready,"weight not ready");tick();}d.weight_valid=0;};
 reset();for(unsigned dim:{16u,64u,128u})for(unsigned n=0;n<6;n++)run(fixture(dim,n,n==0));
 reset();for(unsigned n=0;n<64;n++)run(fixture(16,n,n==0));
 // A fresh tile must discard prior numerator even without global reset.
 run(fixture(128,17,true));run(fixture(16,18,true));
 // Exact cancellation and order-sensitive precision witnesses, with supported normal operands.
 Tile p=fixture(16,0,true);p.valid=0xffff;for(unsigned k=0;k<16;k++){p.keep[k]=0xffff;for(unsigned l=0;l<16;l++)p.w[k][l]=bits(1.0f);}for(auto&r:p.v)r.fill(0);p.v[0][0]=bits(16777216.0f);p.v[0][1]=bits(1.0f);p.v[0][2]=bits(-16777216.0f);p.v[1][0]=bits(2.001953125f);p.w[0][0]=bits(0.50048828125f);p.v[1][1]=bits(-1.0f);run(p);p.fresh=false;p.alpha.fill(bits(0.5f));run(p);
 // An entirely masked tile preserves/rescales history; a fresh masked tile produces zero.
 Tile empty=fixture(16,0,true);empty.valid=0;empty.keep.fill(0);for(auto&r:empty.w)r.fill(0);run(empty);empty.fresh=false;empty.alpha.fill(0);run(empty);
 // Masked lanes may contain finite nonzero weights: keep/row validity, not
 // a software convention of zeroing weights, must suppress their products.
 {Tile t=fixture(16,7,true);for(unsigned k=0;k<16;k++)for(unsigned l=0;l<16;l++)if(!(t.keep[k]&(1u<<l)))t.w[k][l]=bits(0.75f);run(t);t.fresh=false;for(unsigned l=0;l<15;l++)t.alpha[l]=bits(0.5f);run(t);}
 // A newly valid query row has no history and requires zero alpha, while
 // already valid rows retain their rescaled numerator.
 {Tile t=fixture(16,8,true);t.valid=0x3fff;for(auto&k:t.keep)k&=0x3fff;run(t);t=fixture(16,9,false);t.alpha[14]=0;run(t);}
 // Invalid descriptors and data must latch a fault, not yield a partial result.
 for(unsigned dim:{0u,15u,17u,32u,255u}){Tile t=fixture(16,0,true);t.dim=dim;begin(t);fault();}
 for(uint32_t b:{0x7fc00000u,0x7f800000u,0x00000001u}){Tile t=fixture(16,0,true);t.alpha[0]=b;begin(t);fault();}
 run(fixture(16,0,true));{Tile t=fixture(64,1,false);begin(t);fault();}
 {Tile t=fixture(16,0,true);begin(t);d.weight_valid=1;d.weight_index=1;d.weight_keep=0;for(unsigned l=0;l<16;l++)d.weight_bits[l]=0;tick();d.weight_valid=0;fault();}
 for(uint32_t b:{0x7fc00000u,0x7f800000u,0x00000001u}){Tile t=fixture(16,0,true);t.w[0][15]=b;begin(t);sendw(t,1);fault();}
 {Tile t=fixture(16,0,true);begin(t);sendw(t,16);d.value_valid=1;d.value_index=1;for(unsigned k=0;k<16;k++)d.value_bits[k]=0;tick();d.value_valid=0;fault();}
 for(uint32_t b:{0x7fc00000u,0x7f800000u,0x00000001u}){Tile t=fixture(16,0,true);begin(t);sendw(t,16);d.value_valid=1;d.value_index=0;for(unsigned k=0;k<16;k++)d.value_bits[k]=k==15?b:0;tick();d.value_valid=0;fault();}
 // Semantic state invariants: no implicit history, no dropped rows, no new-row history.
 {Tile t=fixture(16,0,false);begin(t);fault();}
 {Tile t=fixture(16,0,true);t.alpha[0]=bits(0.5f);begin(t);fault();}
 {Tile t=fixture(16,0,true);t.alpha[15]=bits(1.0f);begin(t);fault();}
 run(fixture(16,0,true));{Tile t=fixture(16,1,false);t.valid=0x3fff;begin(t);fault();}
 for(uint32_t b:{0xbf000000u,0x3fc00000u}){Tile t=fixture(16,0,true);t.w[0][0]=b;begin(t);sendw(t,1);fault();}
 {Tile t=fixture(16,0,true);t.keep[0]|=0x8000;begin(t);sendw(t,1);fault();}
 // Legal result FTZ, both signs, exact failing real-model operands,
 // subsequent nonzero additions, and history scaling through minimum normal.
 for(uint32_t value:{0x00800000u,0x80800000u,0xbe29f18cu}){
  Tile t=fixture(16,0,true);t.valid=1;t.alpha.fill(0);
  for(unsigned k=0;k<16;k++){t.keep[k]=1;t.w[k].fill(0);}
  for(auto&r:t.v)r.fill(0);
  t.w[0][0]=value==0xbe29f18cu?0x00d78a6eu:bits(0.5f);
  for(unsigned f=0;f<16;f++)t.v[f][0]=value;
  // Feature 0 remains zero; feature 1 proves computation continues.
  t.w[1][0]=bits(1.0f);t.v[1][1]=bits(0.25f);
  run(t);
 }
 {Tile t=fixture(16,0,true);t.valid=1;t.alpha.fill(0);
  for(unsigned k=0;k<16;k++){t.keep[k]=1;t.w[k].fill(0);}
  for(auto&r:t.v)r.fill(0);
  t.w[0][0]=bits(1.0f);for(auto&r:t.v)r[0]=0x00800000u;run(t);
  t.fresh=false;t.alpha[0]=bits(0.5f);for(auto&r:t.v)r.fill(0);run(t);
 }
 // Overflow still fails before any output, despite permitting result FTZ.
 {Tile t=fixture(16,0,true);for(unsigned k=0;k<16;k++){t.keep[k]=1;t.w[k].fill(0);t.w[k][0]=bits(1.0f);}begin(t);sendw(t,16);d.value_valid=1;d.value_index=0;for(unsigned k=0;k<16;k++)d.value_bits[k]=k<2?0x7f7fffffu:0;eval();ck(d.value_ready,"fault feature ready");tick();d.value_valid=0;for(unsigned c=0;c<24&&!d.protocol_error;c++){ck(!d.out_valid,"numeric fault leaked output");tick();}fault();}
 // Reset while incomplete weights and while computing a feature must discard context.
 {Tile t=fixture(16,0,true);begin(t);sendw(t,7);reset();run(fixture(16,4,true));}
 {Tile t=fixture(16,0,true);begin(t);sendw(t,16);d.value_valid=1;d.value_index=0;for(unsigned k=0;k<16;k++)d.value_bits[k]=t.v[0][k];eval();ck(d.value_ready,"initial feature ready");tick();d.value_valid=0;for(unsigned c=0;c<4;c++)tick();reset();run(fixture(16,5,true));}
 // Reset at the first blocked output: discard shadow and committed context.
 {Tile t=fixture(16,0,true);begin(t);sendw(t,16);unsigned sent=0;d.out_ready=0;for(unsigned c=0;c<2000&&!d.out_valid;c++){d.value_valid=sent<t.dim;d.value_index=sent;for(unsigned k=0;k<16;k++)d.value_bits[k]=sent<t.dim?t.v[sent][k]:0;eval();bool fire=d.value_valid&&d.value_ready;tick();if(fire)sent++;}ck(d.out_valid&&sent==16,"reset-output setup");reset();run(fixture(16,6,true));}
 // Reset at every phase of SCALE and all 16 dependent key accumulations.
 for(unsigned abort_after=0;abort_after<85;abort_after++){
  Tile t=fixture(16,0,true);begin(t);sendw(t,16);
  d.value_valid=1;d.value_index=0;
  for(unsigned k=0;k<16;k++)d.value_bits[k]=t.v[0][k];
  eval();ck(d.value_ready,"phase reset initial value ready");tick();d.value_valid=0;
  for(unsigned c=0;c<abort_after;c++)tick();
  reset();run(fixture(16,5,true));
 }
 // Reset in the newly inserted output load cycle after a non-final handshake.
 for(unsigned stop:{0u,7u,14u}) {
  reset();Tile t=fixture(16,0,true);begin(t);sendw(t,16);
  unsigned sent=0,got=0;d.out_ready=1;
  for(unsigned c=0;c<4000&&got<=stop;c++) {
   d.value_valid=sent<t.dim;d.value_index=sent;
   for(unsigned k=0;k<16;k++)d.value_bits[k]=sent<t.dim?t.v[sent][k]:0;
   eval();bool vf=d.value_valid&&d.value_ready,of=d.out_valid&&d.out_ready;
   if(of)ck(d.out_index==got,"prefetch reset index");
   tick();if(vf)sent++;if(of)got++;
  }
  ck(got==stop+1,"prefetch reset setup timeout");
  eval();ck(!d.out_valid&&!d.tile_done&&!d.begin_ready,"prefetch leaked publication");
  reset();run(fixture(16,6,true));
 }
 std::printf("PASS: 3 PV output-prefetch reset/restart cases\n");
 std::printf("PASS: 85 PV arithmetic phase reset/restart cases\n");
 std::printf("PASS: PV accumulator tiles=%u output_words=%u stalled_checks=%u rejected=%u resets=%u cycles=%u; FP32 FMA then signed result FTZ recurrence, normal/zero inputs\n",tiles,words,stalls,rejects,resets,cycles);d.final();
}
