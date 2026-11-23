#include "Vboard_guard_test_shell.h"
#include "verilated.h"
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <random>
#include <string>

static uint64_t checks=0,edges=0;
static void require(bool ok,const std::string& why) {
 if(!ok){std::cerr<<"FAIL: "<<why<<" at check="<<checks<<" edge="<<edges<<"\n";std::exit(1);}
}
static bool supported(unsigned x){return x==16||x==64||x==128;}
static bool valid_span(uint64_t address,uint64_t bytes,uint64_t base,uint64_t limit){
 const __uint128_t end=__uint128_t(address)+bytes;
 return (address%32)==0 && address>=base && end<=__uint128_t(limit);
}
static bool expected(const Vboard_guard_test_shell& d,uint64_t base,uint64_t limit){
 return !(base<limit && supported(d.head_dim)&&supported(d.value_dim) &&
   valid_span(d.qk_address,uint64_t(d.head_dim)*64,base,limit)&&
   valid_span(d.value_address,uint64_t(d.value_dim)*64,base,limit)&&
   (!d.last_tile||valid_span(d.output_address,uint64_t(d.value_dim)*64,base,limit)));
}
static void check(Vboard_guard_test_shell& d){
 d.eval();checks++;
 require(bool(d.invalid_zero)==expected(d,0,0x10000000),"zero-base descriptor guard");
 require(bool(d.invalid_offset)==expected(d,0x1000,0x10000),"nonzero-base descriptor guard");
 require(d.invalid_empty,"invalid parameter window must reject every descriptor");
}
static void tick(Vboard_guard_test_shell& d){d.clk=0;d.eval();d.clk=1;d.eval();edges++;d.clk=0;d.eval();}
static void reset(Vboard_guard_test_shell& d){
 d.reset=1;d.eval();require(!d.ready&&d.flush,"reset must close ready immediately");
 for(unsigned i=0;i<3;i++){tick(d);require(!d.ready&&d.flush,"ready during reset");}
 d.reset=0;d.eval();require(!d.ready&&d.flush,"reset release must not skip flushing");
}
int main(int argc,char** argv){
 Verilated::commandArgs(argc,argv);Vboard_guard_test_shell d;
 d.clk=0;d.reset=1;d.head_dim=16;d.value_dim=16;d.last_tile=1;
 d.qk_address=0x2000;d.value_address=0x3000;d.output_address=0x4000;
 reset(d);
 for(unsigned pass=0;pass<2;pass++){
   for(unsigned n=1;n<=96;n++){
     require(!d.ready&&d.flush,"flush must precede every one of 96 startup edges");
     tick(d);
     require(bool(d.ready)==(n==96) && bool(d.flush)==(n!=96),"off-by-one in 96-edge startup");
   }
   for(unsigned n=0;n<64;n++){tick(d);require(d.ready&&!d.flush,"startup must remain open");}
   if(pass==0)reset(d);
 }
 for(unsigned hd:{16,64,128})for(unsigned vd:{16,64,128}){
   d.head_dim=hd;d.value_dim=vd;d.last_tile=1;
   for(uint64_t limit:{uint64_t(0x10000),uint64_t(0x10000000)}){
     d.qk_address=limit-uint64_t(hd)*64;
     d.value_address=limit-uint64_t(vd)*64;d.output_address=d.value_address;
     check(d);
     // Mutate each physical span separately, including exact exclusive-end
     // boundary, one aligned beat over, misalignment and 64-bit carry.
     for(unsigned field=0;field<3;field++){
       const uint64_t original=field==0?d.qk_address:field==1?d.value_address:d.output_address;
       for(uint64_t address:{original,original+32,original+1,uint64_t(0),uint64_t(0xfe0),
           uint64_t(0x1000),uint64_t(0x100000000),UINT64_MAX-31,UINT64_MAX}){
         if(field==0)d.qk_address=address;else if(field==1)d.value_address=address;else d.output_address=address;
         check(d);
       }
       if(field==0)d.qk_address=original;else if(field==1)d.value_address=original;else d.output_address=original;
     }
   }
 }
 d.head_dim=16;d.value_dim=128;d.qk_address=0x1000;d.value_address=0x2000;d.last_tile=0;
 for(uint64_t out:{uint64_t(1),UINT64_MAX,UINT64_MAX-31,uint64_t(0x100000000)}){
   d.output_address=out;check(d);require(!d.invalid_zero&&!d.invalid_offset,"nonfinal output is unused");
   d.last_tile=1;check(d);require(d.invalid_zero&&d.invalid_offset,"final output must be guarded");d.last_tile=0;
 }
 for(unsigned hd:{0,15,16,32,64,128,255})for(unsigned vd:{0,15,16,32,64,128,255}){
   d.head_dim=hd;d.value_dim=vd;d.last_tile=1;d.qk_address=0x1000;d.value_address=0x2000;d.output_address=0x4000;check(d);
 }
 std::mt19937_64 rng(0xb04d96);
 for(unsigned n=0;n<6000;n++){
   d.head_dim=(n%4==0)?unsigned(rng()%256):unsigned(16u<<(rng()%4));
   d.value_dim=(n%4==0)?unsigned(rng()%256):unsigned(16u<<(rng()%4));
   d.last_tile=rng()&1;
   auto addr=[&](){uint64_t v=rng();return n%3==0?v:(v%0x10002000)&~uint64_t(31);};
   d.qk_address=addr();d.value_address=addr();d.output_address=addr();check(d);
 }
 std::cout<<"PASS: physical guards "<<checks<<" descriptors, zero/nonzero/invalid windows; "
   <<"startup 2 resets, exact 96-edge flush and stable readiness, "<<edges<<" total edges\n";
 d.final();return 0;
}
