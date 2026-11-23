#include "Vonline_softmax.h"
#include <array>
#include <cmath>
#include <cfenv>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <limits>
#include <random>
#ifndef FSA_ONLINE_EXP_PIECES
#define FSA_ONLINE_EXP_PIECES 64
#endif
static constexpr unsigned pieces=FSA_ONLINE_EXP_PIECES;
static_assert(pieces==8||pieces==64,"test supports independently bounded 8/64-piece policies");
static constexpr double exp_bound=pieces==64?0.00005:0.002;
static constexpr double short_sum_bound=pieces==64?0.002:0.02;
static constexpr double long_sum_bound=pieces==64?0.002:0.08;
static uint32_t bits(float x){uint32_t b;std::memcpy(&b,&x,4);return b;}
static float val(uint32_t b){float x;std::memcpy(&x,&b,4);return x;}
static void ck(bool b,const char*m){if(!b){std::fprintf(stderr,"FAIL: %s\n",m);std::exit(1);}}
// Independent host reproduction of the documented arithmetic order.
// Constants are recomputed from analytic secant endpoints, never read from RTL.
static uint32_t pwl_exp(float score,float maximum){
 float delta=std::fma(maximum,-1.0f,score);
 float x=std::fma(delta,val(0x3fb8aa3bu),0.0f);
 if(x==0)return bits(1.0f);if(x<=-126)return 0;
 ck(x<0,"oracle positive exp argument");
 int integral=int(x);float frac=x-float(integral);
 if(frac==0)return bits(std::ldexp(1.0f,integral));
 unsigned part=unsigned(-frac*pieces);unsigned idx=pieces-1-part;
 double step=1.0/double(pieces);double x0=-1.0+double(idx)/pieces,x1=x0+step;
 float slope=float((std::exp2(x1)-std::exp2(x0))/step);
 float intercept;
 double exact_slope=(std::exp2(x1)-std::exp2(x0))/step;
 intercept=float(std::exp2(x0)-exact_slope*x0);
 return bits(std::ldexp(std::fma(frac,slope,intercept),integral));
}
using Row=std::array<uint32_t,16>;
struct Tile {std::array<Row,16> score{};std::array<uint16_t,16> keep{};Row maximum{};uint16_t valid=0;};
static void maxima(Tile&t){t.valid=0;t.maximum={};for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)if(t.keep[b]&(1u<<l)){if(!(t.valid&(1u<<l))||val(t.score[b][l])>val(t.maximum[l]))t.maximum[l]=t.score[b][l];t.valid|=1u<<l;}}
int main(){
 static_assert(sizeof(float)==4&&std::numeric_limits<float>::is_iec559,"binary32 required");ck(std::fegetround()==FE_TONEAREST,"RNE required");
 Vonline_softmax d;std::mt19937 rng(0x0a11ce);unsigned cycles=0,tiles=0,words=0,states=0,rejects=0,stall_checks=0;double worst_exp=0,worst_sum=0,long_stream_error=0;unsigned long_stream_words=0;
 Row hist_max{},hist_den{};uint16_t hist_valid=0;std::array<double,16> ideal_den{};
 auto eval=[&](){d.clk=0;d.eval();};auto tick=[&](){d.clk=1;d.eval();cycles++;d.clk=0;d.eval();};
 auto reset=[&](){d.reset=1;d.begin_valid=0;d.in_valid=0;d.out_ready=0;tick();tick();d.reset=0;eval();ck(!d.protocol_error&&!d.out_valid&&!d.busy,"reset flush");hist_max={};hist_den={};hist_valid=0;ideal_den={};};
 auto begin=[&](const Tile&t,bool fresh){d.fresh=fresh;d.tile_max_valid=t.valid;for(unsigned l=0;l<16;l++)d.tile_max_bits[l]=t.maximum[l];d.begin_valid=1;eval();ck(d.begin_ready,"begin not ready");tick();d.begin_valid=0;};
 auto fault=[&](){eval();ck(d.protocol_error,"invalid transaction did not fault");for(unsigned c=0;c<8;c++){d.begin_valid=1;d.in_valid=1;d.out_ready=1;eval();ck(!d.begin_ready&&!d.in_ready&&!d.out_valid,"fault did not fail closed");tick();}rejects++;reset();};
 auto approx=[&](uint32_t actual,double expected,const char*msg){double x=val(actual);ck(std::isfinite(x)&&x>=0,"invalid exp output");if(expected<1e-37){ck(std::fabs(x-expected)<2e-37,"underflow clamp bound");return;}double err=std::fabs(x-expected)/expected;worst_exp=std::max(worst_exp,err);if(err>exp_bound){std::fprintf(stderr,"actual %.10g expected %.10g relative %.8g\n",x,expected,err);ck(false,msg);}};
 auto run=[&](const Tile&t,bool fresh,double cumulative_bound=short_sum_bound,bool long_stream=false){
  Row nextmax{},alpha{},den{};uint16_t nextvalid=t.valid|(fresh?0:hist_valid);std::array<std::array<uint32_t,16>,16> weight{};std::array<double,16> nextideal{};
  for(unsigned l=0;l<16;l++){
   bool old=!fresh&&(hist_valid&(1u<<l)),now=t.valid&(1u<<l);
   nextmax[l]=old?hist_max[l]:t.maximum[l];if(now&&(!old||val(t.maximum[l])>val(nextmax[l])))nextmax[l]=t.maximum[l];
   if(!(nextvalid&(1u<<l)))nextmax[l]=0;
   nextideal[l]=old?ideal_den[l]*std::exp(double(val(hist_max[l]))-val(nextmax[l])):0;
   for(unsigned b=0;b<16;b++)if(t.keep[b]&(1u<<l))nextideal[l]+=std::exp(double(val(t.score[b][l]))-val(nextmax[l]));
  }
  begin(t,fresh);unsigned sent=0,got=0;bool done=false,held=false;Row heldbits{},heldalpha{},heldmax{},heldden{};unsigned heldindex=0,heldkeep=0,heldvalid=0;
  for(unsigned c=0;c<20000&&!done;c++){
   // Every live descriptor bit is poisoned after its accepted begin edge.
   d.fresh=!fresh;d.tile_max_valid=~t.valid;for(unsigned l=0;l<16;l++)d.tile_max_bits[l]=0x7fc00001;
   d.begin_valid=0;d.in_valid=sent<16&&(rng()%4!=0);d.in_index=sent&15;d.in_keep=sent<16?t.keep[sent]:0;
   for(unsigned l=0;l<16;l++)d.in_bits[l]=sent<16?t.score[sent][l]:0;
   d.out_ready=c>120&&rng()%3!=0;eval();ck(!d.protocol_error,"legal tile fault");
   if(held){ck(d.out_valid&&d.out_index==heldindex&&d.out_keep==heldkeep&&d.max_valid==heldvalid,"stalled metadata changed");for(unsigned l=0;l<16;l++)ck(d.out_bits[l]==heldbits[l]&&d.alpha_bits[l]==heldalpha[l]&&d.max_bits[l]==heldmax[l]&&d.denominator_bits[l]==heldden[l],"stalled value changed");stall_checks++;}
   if(d.out_valid){
    ck(sent==16&&got<16,"premature/extra output");ck(d.busy&&!d.begin_ready,"busy dropped before output drained");ck(d.out_index==got&&d.out_keep==t.keep[got],"output mask/index");ck(d.max_valid==nextvalid,"row valid union");
    for(unsigned l=0;l<16;l++){
     ck(d.max_bits[l]==nextmax[l]||((d.max_bits[l]&0x7fffffffu)==0&&(nextmax[l]&0x7fffffffu)==0),"cross-tile maximum (signed zeros numerically equal)");
     if(got==0){alpha[l]=d.alpha_bits[l];den[l]=d.denominator_bits[l];bool old=!fresh&&(hist_valid&(1u<<l));approx(alpha[l],old?std::exp(double(val(hist_max[l]))-val(nextmax[l])):0,"alpha rescale");ck(alpha[l]==(old?pwl_exp(val(hist_max[l]),val(nextmax[l])):0),"alpha exact PWL oracle");}
     ck(d.alpha_bits[l]==alpha[l]&&d.denominator_bits[l]==den[l],"state changed across tile outputs");
     if(t.keep[got]&(1u<<l)){approx(d.out_bits[l],std::exp(double(val(t.score[got][l]))-val(nextmax[l])),"exp weight approximation");ck(d.out_bits[l]==pwl_exp(val(t.score[got][l]),val(nextmax[l])),"weight exact PWL oracle");}else ck(d.out_bits[l]==0,"masked weight not zero");
    }
   }
   held=d.out_valid&&!d.out_ready;heldindex=d.out_index;heldkeep=d.out_keep;heldvalid=d.max_valid;for(unsigned l=0;l<16;l++){heldbits[l]=d.out_bits[l];heldalpha[l]=d.alpha_bits[l];heldmax[l]=d.max_bits[l];heldden[l]=d.denominator_bits[l];}
   bool takein=d.in_valid&&d.in_ready,takeout=d.out_valid&&d.out_ready;
   if(takeout)for(unsigned l=0;l<16;l++)weight[got][l]=d.out_bits[l];
   if(d.tile_done){ck(got==16,"early done");done=true;}
   tick();if(takein)sent++;if(takeout){got++;words+=16;}
  }
  ck(done&&sent==16&&got==16,"tile timeout");
  for(unsigned l=0;l<16;l++){
   float expected=std::fma(!fresh&&(hist_valid&(1u<<l))?val(hist_den[l]):0.0f,val(alpha[l]),0.0f);
   for(unsigned b=0;b<16;b++)expected=std::fma(expected,1.0f,val(weight[b][l]));
   if(bits(expected)!=den[l]){std::fprintf(stderr,"den lane %u actual %08x expected %08x\n",l,den[l],bits(expected));ck(false,"denominator recurrence/order");}
   double err=nextideal[l]>0?std::fabs(val(den[l])-nextideal[l])/nextideal[l]:std::fabs(val(den[l]));worst_sum=std::max(worst_sum,err);ck(err<cumulative_bound,"independent ideal denominator drift exceeded preset stream bound");if(long_stream)long_stream_error=std::max(long_stream_error,err);states++;
  }
  hist_max=nextmax;hist_den=den;hist_valid=nextvalid;ideal_den=nextideal;tiles++;if(long_stream)long_stream_words+=256;
 };
 auto fixture=[&](unsigned n){Tile t;for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++){
  // Nonzero quarter scores avoid denormals; whole empty rows exercise state validity.
  float x=float(int((b*17+l*11+n*3)%81)-65)*0.25f;
  if(n%4==1)x+=24;if(n%4==2)x-=16;
  t.score[b][l]=bits(x);bool keep=(l!=15)&&(n%6!=0||l%3!=0)&&(b<=((l+n)%16));if(n%9==0)keep=false;
  if(keep)t.keep[b]|=1u<<l;else t.score[b][l]=bits(32768.0f);
 }maxima(t);return t;};
 reset();for(unsigned group=0;group<6;group++)for(unsigned n=0;n<10;n++)run(fixture(group*10+n),n==0);
 // 64 consecutive key tiles: the count corresponding to seq1024/16,
 // but independent score fixtures, not an end-to-end attention/model claim.
 // Per-tile increasing fractional max makes all 63 history rescalings nontrivial.
 // Predeclared cumulative bound: 8 pieces -> 8%; 64 pieces -> 0.2%.
 // These are ideal-exp numerical bounds, separate from exact PWL/state checks.
 for(unsigned n=0;n<64;n++){Tile stream;for(unsigned b=0;b<16;b++){stream.keep[b]=0xffff;for(unsigned l=0;l<16;l++)stream.score[b][l]=bits(-2.0f+float(n)/32+float(l)/16-float(b)/8);}maxima(stream);run(stream,n==0,long_sum_bound,true);}
 // Explicit negative maxima, valid zeros, empty-new preserving old, empty-old to valid.
 Tile t;for(unsigned b=0;b<16;b++){t.keep[b]=0xffff;for(unsigned l=0;l<16;l++)t.score[b][l]=bits(-float(b+1)*0.25f);}maxima(t);run(t,true);Tile empty;run(empty,false);run(empty,true);run(t,false);
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=0;maxima(t);run(t,false);
 // Large negative finite deltas explicitly test FTZ-clamped tiny exponential.
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=bits(b==0?0.0f:-100.0f);maxima(t);run(t,true);
 // Natural deltas around base2=-126, including exact-normal threshold neighbors.
 for(float edge:{-87.33653f,-87.33654f,-87.33655f}){for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=bits(b==0?0.0f:edge);maxima(t);run(t,true);}
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=0x80000000u;maxima(t);run(t,true);
 // Equal maxima with differing zero signs across tiles have identical semantics.
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=0;maxima(t);run(t,false);
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)t.score[b][l]=0x80000000u;maxima(t);run(t,false);
 // Reset aborts an in-progress capture and a fully computed stalled output.
 begin(t,false);d.in_valid=1;d.in_index=0;d.in_keep=t.keep[0];for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[0][l];tick();reset();run(t,false);
 begin(t,false);for(unsigned b=0;b<16;b++){d.in_valid=1;d.in_index=b;d.in_keep=t.keep[b];for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[b][l];eval();ck(d.in_ready,"capture ready");tick();}d.in_valid=0;d.out_ready=0;for(unsigned c=0;c<20000&&!d.out_valid;c++)tick();ck(d.out_valid,"stalled reset fixture timeout");reset();run(t,false);
 // Abort every arithmetic-cycle boundary, including validation and commit.
 // A non-fresh restart after reset must not inherit partial denominator/history.
 #ifdef FSA_ONLINE_INTERNAL_PIPELINE
 const unsigned abort_count=239;
#else
 const unsigned abort_count=86;
#endif
 for(unsigned abort_after=0;abort_after<abort_count;abort_after++){
  begin(t,false);
  for(unsigned b=0;b<16;b++){
   d.in_valid=1;d.in_index=b;d.in_keep=t.keep[b];
   for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[b][l];
   eval();ck(d.in_ready,"reset sweep capture ready");tick();
  }
  d.in_valid=0;d.out_ready=0;
  for(unsigned c=0;c<abort_after;c++)tick();
  reset();run(t,false);
 }
 std::printf("PASS: %u arithmetic-boundary reset/restart cases\n",abort_count);
 // Bad descriptors, sequence indices, input domain and maxima correspondence.
 Tile bad=t;bad.maximum[3]=0x7f800000;begin(bad,true);fault();
 begin(t,true);d.in_valid=1;d.in_index=1;d.in_keep=t.keep[0];for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[0][l];tick();fault();
 for(uint32_t v:{0x7f800000u,0xff800000u,0x7fc00001u,0x00000001u}){begin(t,true);d.in_valid=1;d.in_index=0;d.in_keep=0xffff;for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[0][l];d.in_bits[3]=v;tick();fault();}
 bad=t;bad.maximum[0]=bits(1.0f);begin(bad,true);for(unsigned b=0;b<16;b++){d.in_valid=1;d.in_index=b;d.in_keep=t.keep[b];for(unsigned l=0;l<16;l++)d.in_bits[l]=t.score[b][l];tick();}d.in_valid=0;for(unsigned c=0;c<200&&!d.protocol_error;c++)tick();fault();
 // Invalid absent-row payload cannot silently become a real row maximum.
 bad={};bad.maximum[0]=bits(1.0f);begin(bad,true);fault();
 auto feed_bad_tile=[&](const Tile&descriptor,const Tile&input){
  begin(descriptor,true);d.out_ready=1;
  for(unsigned b=0;b<16;b++){d.in_valid=1;d.in_index=b;d.in_keep=input.keep[b];for(unsigned l=0;l<16;l++)d.in_bits[l]=input.score[b][l];eval();ck(!d.out_valid,"invalid partial tile escaped");tick();}
  d.in_valid=0;for(unsigned c=0;c<200&&!d.protocol_error;c++){ck(!d.out_valid,"invalid tile escaped arithmetic validation");tick();}fault();
 };
 bad=t;bad.valid&=~1u;bad.maximum[0]=0;feed_bad_tile(bad,t);
 // All operands are normal/finite: failure is specifically the intermediate
 // subtraction, then separately the log2(e) multiplication, not input screening.
 Tile extreme=t;
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)extreme.score[b][l]=bits(b==0?std::numeric_limits<float>::max():-std::numeric_limits<float>::max());
 maxima(extreme);feed_bad_tile(extreme,extreme);
 for(unsigned b=0;b<16;b++)for(unsigned l=0;l<16;l++)extreme.score[b][l]=bits(b==0?3.0e38f:0.0f);
 maxima(extreme);feed_bad_tile(extreme,extreme);
 std::printf("POLICY: %u PWL pieces, exp relative bound %.9g, short-stream denominator bound %.9g, 64-tile denominator bound %.9g\n",pieces,exp_bound,short_sum_bound,long_sum_bound);
 std::printf("PASS: 64-tile rising-max stream: %u weights; max ideal denominator relative error %.9g (preset bound %.9g), exact PWL and recurrence checks\n",long_stream_words,long_stream_error,long_sum_bound);
 std::printf("PASS: online softmax state %u tiles, %u weights, %u row recurrences, %u stalled checks, %u rejected transactions, %u cycles; max exp relative error %.9g, ideal denominator relative error %.9g\n",tiles,words,states,stall_checks,rejects,cycles,worst_exp,worst_sum);
}
