#include "Vattention_control_bridge.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
struct Bench{
 Vattention_control_bridge d;std::mt19937 rng{79091};unsigned cycles=0,writes=0,reads=0,liteWrites=0,liteReads=0,bStalls=0,rStalls=0;
 std::array<uint32_t,64> mem{};bool maw=false,mw=false,mb=false,mr=false;uint32_t data=0,mrdata=0;unsigned addr=0,strb=0,bd=0,rd=0;
 bool heldB=false,heldR=false;unsigned oldBID=0,oldBResp=0,oldRID=0,oldRResp=0;uint32_t oldRData=0;bool oldRLast=false;
 bool heldMAW=false,heldMW=false,heldMAR=false;unsigned oldMAW=0,oldMAR=0,oldMStrb=0;uint32_t oldMW=0;
 unsigned mockBResp=0,mockRResp=0;
 void ck(bool x,const char*s){if(!x){std::fprintf(stderr,"FAIL control bridge %s cycle=%u\n",s,cycles);std::exit(1);}}
 void eval(){d.clk=0;d.eval();}
 void step(){
  d.m_aw_ready=!maw&&!mb&&(rng()%3!=0);d.m_w_ready=!mw&&!mb&&(rng()%3!=0);
  if(maw&&mw&&!mb&&++bd>=4){mb=true;for(unsigned byte=0;byte<4;byte++)if(strb&(1u<<byte))mem[addr/4]=(mem[addr/4]&~(255u<<(8*byte)))|(data&(255u<<(8*byte)));liteWrites++;}
  d.m_b_valid=mb;d.m_b_resp=mockBResp;
  d.m_ar_ready=!mr&&(rng()%3!=0);d.m_r_valid=mr&&rd++>=3;d.m_r_data=mrdata;d.m_r_resp=mockRResp;eval();
  if(heldB)ck(d.s_b_valid&&d.s_b_id==oldBID&&d.s_b_resp==oldBResp,"held full B changed");
  if(heldR)ck(d.s_r_valid&&d.s_r_id==oldRID&&d.s_r_resp==oldRResp&&d.s_r_data==oldRData&&d.s_r_last==oldRLast,"held full R changed");
  heldB=d.s_b_valid&&!d.s_b_ready;oldBID=d.s_b_id;oldBResp=d.s_b_resp;if(heldB)bStalls++;
  heldR=d.s_r_valid&&!d.s_r_ready;oldRID=d.s_r_id;oldRResp=d.s_r_resp;oldRData=d.s_r_data;oldRLast=d.s_r_last;if(heldR)rStalls++;
  if(heldMAW)ck(d.m_aw_valid&&d.m_aw_address==oldMAW,"held Lite AW changed");if(heldMW)ck(d.m_w_valid&&d.m_w_data==oldMW&&d.m_w_strb==oldMStrb,"held Lite W changed");if(heldMAR)ck(d.m_ar_valid&&d.m_ar_address==oldMAR,"held Lite AR changed");
  heldMAW=d.m_aw_valid&&!d.m_aw_ready;oldMAW=d.m_aw_address;heldMW=d.m_w_valid&&!d.m_w_ready;oldMW=d.m_w_data;oldMStrb=d.m_w_strb;heldMAR=d.m_ar_valid&&!d.m_ar_ready;oldMAR=d.m_ar_address;
  if(d.m_aw_valid&&d.m_aw_ready){ck(!maw,"duplicate Lite AW");maw=true;addr=d.m_aw_address;ck(!(addr&3),"unaligned Lite AW");}
  if(d.m_w_valid&&d.m_w_ready){ck(!mw,"duplicate Lite W");mw=true;data=d.m_w_data;strb=d.m_w_strb;}
  if(d.m_b_valid&&d.m_b_ready){ck(maw&&mw,"Lite B without pair");maw=mw=mb=false;bd=0;}
  if(d.m_ar_valid&&d.m_ar_ready){ck(!mr,"duplicate Lite AR");mr=true;rd=0;ck(!(d.m_ar_address&3),"unaligned Lite AR");mrdata=mem[d.m_ar_address/4];liteReads++;}
  if(d.m_r_valid&&d.m_r_ready){ck(mr,"Lite R without request");mr=false;rd=0;}
  d.clk=1;d.eval();d.m_b_valid=mb;d.m_r_valid=mr&&rd>3;d.clk=0;d.eval();cycles++;
 }
 void reset(){ck(!maw&&!mw&&!mb&&!mr,"nonquiescent mock reset");d.reset=1;d.s_aw_valid=d.s_w_valid=d.s_ar_valid=0;d.s_b_ready=d.s_r_ready=0;heldB=heldR=heldMAW=heldMW=heldMAR=false;for(unsigned i=0;i<3;i++)step();d.reset=0;eval();ck(!d.s_b_valid&&!d.s_r_valid&&!d.m_aw_valid&&!d.m_w_valid&&!d.m_ar_valid,"reset recovery");}
 void write(uint64_t address,unsigned id,unsigned len=0,unsigned size=2,unsigned burst=1,unsigned lock=0,unsigned order=0,unsigned lastMode=0,unsigned resp=0,uint32_t payload=0xabc01234,unsigned mask=15){
  unsigned before=liteWrites;d.s_aw_address=address;d.s_aw_id=id;d.s_aw_len=len;d.s_aw_size=size;d.s_aw_burst=burst;d.s_aw_lock=lock;d.s_b_ready=0;
  bool aw=false;unsigned pos=0;for(unsigned n=0;;n++){d.s_aw_valid=!aw&&(order!=2||n>=7);d.s_w_valid=pos<=len&&(order!=1||n>=7);d.s_w_data=payload+pos;d.s_w_strb=mask;d.s_w_last=lastMode==1?pos==0:lastMode==2?0:pos==len;eval();bool af=d.s_aw_valid&&d.s_aw_ready,wf=d.s_w_valid&&d.s_w_ready;step();aw|=af;if(wf)pos++;if(pos<=len)ck(!d.s_b_valid,"B before declared W beat count drained");if(aw&&pos==len+1)break;ck(n<10000,"full AW/W timeout");}
  d.s_aw_valid=d.s_w_valid=0;unsigned guard=0;while(!d.s_b_valid){step();ck(++guard<10000,"full B timeout");}ck(d.s_b_id==id&&d.s_b_resp==resp,"full B identity/response");for(unsigned i=0;i<7;i++)step();d.s_b_ready=1;step();d.s_b_ready=0;writes++;
  bool valid=(address>=0x9000&&address<0x9100&&!(address&3)&&!len&&size==2&&burst<2&&!lock&&lastMode!=2);
  ck(liteWrites-before==unsigned(valid),"invalid write reached Lite or legal write lost");ck(!maw&&!mw&&!mb,"write mock not drained");
 }
 uint32_t read(uint64_t address,unsigned id,unsigned len=0,unsigned size=2,unsigned burst=1,unsigned lock=0,unsigned resp=0){
  unsigned before=liteReads;d.s_ar_address=address;d.s_ar_id=id;d.s_ar_len=len;d.s_ar_size=size;d.s_ar_burst=burst;d.s_ar_lock=lock;d.s_ar_valid=1;d.s_r_ready=0;for(unsigned n=0;;n++){eval();bool fire=d.s_ar_ready;step();if(fire)break;ck(n<1000,"full AR timeout");}d.s_ar_valid=0;uint32_t result=0;
  for(unsigned beat=0;beat<=len;beat++){unsigned guard=0;while(!d.s_r_valid){step();ck(++guard<1000,"full R timeout");}ck(d.s_r_id==id&&d.s_r_resp==resp&&d.s_r_last==(beat==len),"full R identity/length/last");result=d.s_r_data;if(resp==2)ck(result==0,"error read data nonzero");for(unsigned i=0;i<3;i++)step();d.s_r_ready=1;step();d.s_r_ready=0;}
  reads++;bool valid=(address>=0x9000&&address<0x9100&&!(address&3)&&!len&&size==2&&burst<2&&!lock);ck(liteReads-before==unsigned(valid),"invalid read reached Lite or legal read lost");return result;
 }
};
int main(){Bench b;b.reset();
 for(unsigned id=0;id<16;id++){unsigned offset=(id*12)%256;uint32_t data=0x9abc0000+id;b.write(0x9000+offset,id,0,2,id%2,0,id%3,0,0,data);b.ck(b.read(0x9000+offset,15-id,0,2,id%2)==data,"roundtrip data");}
 b.write(0x90fc,15,0,2,1,0,1,0,0,0x76543210);b.ck(b.read(0x90fc,0)==0x76543210,"last page word decode");
 // Byte strobe pass-through, including zero mask.
 for(unsigned mask=0;mask<16;mask++){uint32_t old=b.mem[0];b.write(0x9000,3,0,2,1,0,mask%3,0,0,0x11223344,mask);uint32_t want=old;for(unsigned i=0;i<4;i++)if(mask&(1u<<i))want=(want&~(255u<<(8*i)))|(0x11223344u&(255u<<(8*i)));b.ck(b.read(0x9000,7)==want,"WSTRB lost");}
 // Full-width high addresses sharing low eight bits must never alias the page.
 for(uint64_t a:{0x8f00ull,0x9100ull,0x19000ull,0x100009000ull,0xffffffffffff9000ull,0x9001ull,0x9002ull,0x9003ull,0x9ffCull}){b.write(a,5,0,2,1,0,1,0,2);b.read(a,12,0,2,1,0,2);}
 for(unsigned size:{0u,1u,3u,7u}){b.write(0x9080,4,0,size,1,0,2,0,2);b.read(0x9080,8,0,size,1,0,2);}
 for(unsigned burst:{2u,3u}){b.write(0x9080,4,0,2,burst,0,0,0,2);b.read(0x9080,8,0,2,burst,0,2);}
 b.write(0x9080,4,0,2,1,1,0,0,2);b.read(0x9080,8,0,2,1,1,2);
 // Invalid declared bursts drain exactly LEN+1 beats even with early or absent
 // WLAST; no side effect. Late beats beyond that contract require caller reset.
 for(unsigned len:{1u,3u,15u,255u})for(unsigned mode:{0u,1u,2u}){b.write(0x90fc,11,len,2,1,0,len%3,mode,2);b.read(0x90fc,13,len,2,1,0,2);if(mode){b.d.s_aw_valid=b.d.s_w_valid=1;b.d.s_aw_address=0x900c;b.d.s_w_data=1;b.d.s_w_last=1;for(unsigned j=0;j<5;j++){b.eval();b.ck(!b.d.s_aw_ready&&!b.d.s_w_ready,"framing fault reopened write ingress");b.step();}b.d.s_aw_valid=b.d.s_w_valid=0;b.reset();}}
 b.write(0x9000,3,0,2,1,0,0,2,2);b.d.s_w_valid=b.d.s_w_last=1;for(unsigned i=0;i<5;i++){b.eval();b.ck(!b.d.s_w_ready&&!b.d.s_aw_ready,"late W consumed as future transaction");b.step();}b.d.s_w_valid=0;b.reset(); // Single-beat missing WLAST.
 // Slave error responses and IDs are preserved for valid transactions.
 b.mockBResp=2;b.write(0x9000,15,0,2,1,0,2,0,2);b.mockBResp=0;b.mockRResp=3;b.read(0x9000,14,0,2,1,0,3);b.mockRResp=0;
 b.ck(b.bStalls&&b.rStalls,"backpressure coverage missing");
 std::printf("PASS: full AXI32 to Lite32 control bridge writes=%u reads=%u Lite_writes=%u Lite_reads=%u Bstall=%u Rstall=%u cycles=%u; full address decode, IDs, independent AW/W, WSTRB, rejected bursts exact-count drain, error read LEN+1, malformed WLAST, no arithmetic claim\n",b.writes,b.reads,b.liteWrites,b.liteReads,b.bStalls,b.rStalls,b.cycles);
}
