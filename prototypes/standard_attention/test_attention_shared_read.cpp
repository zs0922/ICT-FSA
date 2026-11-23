#include "Vattention_shared_read.h"
#include <array>
#include <random>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
struct Request{uint64_t address;unsigned len,size=5,burst=1;};
struct Bench {
 Vattention_shared_read d;std::mt19937 rng{10973};
 std::array<Request,2> booked{};std::array<bool,2> owned{},issued{};
 std::array<unsigned,2> positions{},grants{};
 unsigned cycle=0,requests=0,responses=0,drops=0,stalls=0,dual=0,errors=0;
 bool held=false;Request previous{};unsigned previousID=0;
 void ck(bool v,const char*s){if(!v){std::fprintf(stderr,"FAIL %s cycle=%u\n",s,cycle);std::exit(1);}}
 void evaluate(){d.clk=0;d.eval();}
 void step(){
  evaluate();
  if(held)ck(d.m_ar_valid&&d.m_ar_address==previous.address&&d.m_ar_len==previous.len&&d.m_ar_size==previous.size&&d.m_ar_burst==previous.burst&&d.m_ar_id==previousID,"AR changed under backpressure");
  held=d.m_ar_valid&&!d.m_ar_ready;
  if(held){previous={d.m_ar_address,d.m_ar_len,d.m_ar_size,d.m_ar_burst};previousID=d.m_ar_id;stalls++;}
  if(d.m_ar_valid&&d.m_ar_ready){unsigned id=d.m_ar_id;ck(id<2&&owned[id]&&!issued[id],"external AR owner not booked/duplicate");auto a=booked[id];ck(d.m_ar_address==a.address&&d.m_ar_len==a.len&&d.m_ar_size==a.size&&d.m_ar_burst==a.burst,"external AR payload mismatch");issued[id]=true;positions[id]=0;requests++;}
  // Inspect return routing against independently tracked external AR handshakes.
  unsigned rid=d.m_r_id;bool legal=rid<2&&issued[rid];
  ck(bool(d.fault_now)==bool(!d.reset&&d.m_r_valid&&d.m_r_ready&&!legal),"fault_now not aligned with unexpected R handshake");
  unsigned expectValid=d.m_r_valid&&legal?(1u<<rid):0;
  ck(d.u_r_valid==expectValid,"RID misroute/invalid delivery");
  if(d.m_r_valid&&legal){ck(bool(d.m_r_ready)==bool((d.u_r_ready>>rid)&1),"owner R backpressure not propagated");ck(((d.u_r_last>>rid)&1)==bool(d.m_r_last)&&d.u_r_resp[rid]==d.m_r_resp,"R metadata changed");for(unsigned w=0;w<8;w++)ck(d.u_r_data[rid][w]==d.m_r_data[w],"R payload corruption");}
  if(d.m_r_valid&&d.m_r_ready){if(legal){responses++;positions[rid]++;if(d.m_r_last){owned[rid]=false;issued[rid]=false;}}else{drops++;ck(d.u_r_valid==0,"unsolicited response leaked");}}
  for(unsigned i=0;i<2;i++)if((d.u_ar_valid&d.u_ar_ready)&(1u<<i)){ck(!owned[i],"second outstanding for owner");booked[i]={d.u_ar_address[i],d.u_ar_len[i],d.u_ar_size[i],d.u_ar_burst[i]};owned[i]=true;grants[i]++;}
  if(issued[0]&&issued[1])dual++;
  d.clk=1;d.eval();d.clk=0;d.eval();cycle++;
 }
 void reset(){ck(!owned[0]&&!owned[1]&&!d.m_ar_valid,"nonquiescent reset");d.reset=1;d.u_ar_valid=0;d.u_r_ready=3;d.m_ar_ready=0;d.m_r_valid=0;held=false;for(unsigned i=0;i<3;i++)step();d.reset=0;evaluate();ck(!d.busy&&!d.protocol_error,"reset failed");}
 void req(unsigned i,unsigned len){d.u_ar_address[i]=0x100000+uint64_t(grants[i])*0x1000+i*0x800000;d.u_ar_len[i]=len;d.u_ar_size[i]=5;d.u_ar_burst[i]=1;d.u_ar_valid|=1u<<i;}
 void beat(unsigned i,bool last,unsigned resp=0){d.m_r_id=i;d.m_r_last=last;d.m_r_resp=resp;for(unsigned w=0;w<8;w++)d.m_r_data[w]=0x1e000000u^(i<<24)^(positions[i%2]<<8)^w;d.m_r_valid=1;}
 void drain(){d.u_ar_valid=0;d.u_r_ready=3;d.m_ar_ready=1;unsigned guard=0;while(owned[0]||owned[1]||d.m_ar_valid){d.m_r_valid=0;for(unsigned i=0;i<2;i++)if(issued[i]){beat(i,true);break;}step();ck(++guard<100,"drain timeout");}d.m_r_valid=0;evaluate();}
 void book(unsigned id,unsigned len){req(id,len);unsigned guard=0;for(;;){evaluate();bool fire=(d.u_ar_ready>>id)&1;step();if(fire)break;ck(++guard<100,"book timeout");}d.u_ar_valid&=~(1u<<id);}
};
int main(){
 Bench b;b.reset();
 // Both clients continuously demand work, holding their AR descriptors until
 // accepted. Responses alternate randomly across RID, preserving per-ID order.
 unsigned target=180;bool rv=false;unsigned rid=0,left=0;
 while(b.grants[0]<target||b.grants[1]<target||b.owned[0]||b.owned[1]||b.d.m_ar_valid){
  for(unsigned i=0;i<2;i++)if(!(b.d.u_ar_valid&(1u<<i))&&!b.owned[i]&&b.grants[i]<target)b.req(i,1+b.rng()%16-1);
  b.d.m_ar_ready=b.rng()%3!=0;b.d.u_r_ready=b.rng()%4;
  if(!rv){unsigned candidate=b.rng()%2;if(b.issued[candidate]&&b.rng()%3!=0){rid=candidate;left=b.booked[rid].len+1-b.positions[rid];rv=true;b.beat(rid,left==1);}}
  b.d.m_r_valid=rv;b.evaluate();unsigned accepted=b.d.u_ar_valid&b.d.u_ar_ready;bool rfire=rv&&b.d.m_r_ready;b.step();b.d.u_ar_valid&=~accepted;if(rfire)rv=false;
  b.ck(!b.d.protocol_error,"legal traffic fault");b.ck(b.cycle<100000,"randomized traffic timeout");
 }
 b.d.m_r_valid=0;b.evaluate();b.ck(!b.d.busy&&b.requests==2*target&&b.grants[0]==target&&b.grants[1]==target,"random traffic totals");b.ck(b.dual>0&&b.stalls>0,"concurrency/backpressure missing");
 // RR arbitration: when both idle owners request, each must win within two
 // bookings, even with an AR stall after the first booking.
 for(unsigned trial=0;trial<8;trial++){b.reset();b.req(0,0);b.req(1,0);b.d.m_ar_ready=0;unsigned accepted=0;for(unsigned n=0;n<20;n++){b.evaluate();unsigned fire=b.d.u_ar_valid&b.d.u_ar_ready;b.step();accepted|=fire;b.d.u_ar_valid&=~fire;if(n==4)b.d.m_ar_ready=1;if(accepted==3)break;}b.ck(accepted==3,"arbitration starvation");b.d.m_r_valid=0;b.d.m_ar_ready=1;while(!b.issued[0]||!b.issued[1])b.step();b.d.u_r_ready=3;b.beat(1,true);b.step();b.beat(0,true);b.step();b.d.m_r_valid=0;}
 // RRESP and malformed burst lengths are faithfully delivered to the reader,
 // which owns length/RRESP validation. The router releases only at real RLAST.
 for(unsigned kind=0;kind<3;kind++){b.reset();b.d.m_ar_ready=1;b.book(0,3);while(!b.issued[0])b.step();b.d.u_r_ready=3;unsigned beats=kind==0?1:kind==1?6:4;for(unsigned n=0;n<beats;n++){b.beat(0,n+1==beats,kind==2?2:0);b.step();b.ck(!b.d.protocol_error,"reader-owned RRESP/RLAST diagnosis became router fault");if(n+1<beats)b.ck(b.owned[0],"owner released before RLAST");}b.d.m_r_valid=0;b.ck(!b.owned[0],"owner retained after actual RLAST");}
 // Unknown RID and known RID without an external AR are quarantined. A held
 // already-booked AR remains irrevocable after the error, and must drain.
 for(unsigned kind=0;kind<3;kind++){
  b.reset();b.d.m_ar_ready=0;b.book(0,1);b.evaluate();b.ck(b.d.m_ar_valid,"held AR fixture");
  b.d.u_r_ready=0;b.beat(kind==0?3:kind==1?1:0,true);b.step();b.ck(b.d.protocol_error,"invalid RID failed to latch fault");b.errors++;b.d.m_r_valid=0;
  b.req(1,0);for(unsigned j=0;j<8;j++){b.evaluate();b.ck(b.d.u_ar_ready==0&&b.d.m_ar_valid,"fault accepted new owner or cancelled AR");b.step();}
  b.d.u_ar_valid=0;b.d.m_ar_ready=1;b.step();b.ck(b.issued[0],"committed AR lost after fault");b.d.u_r_ready=3;b.beat(0,false);b.step();b.beat(0,true);b.step();b.d.m_r_valid=0;b.evaluate();b.ck(b.d.protocol_error&&!b.owned[0]&&!b.d.m_ar_valid,"fault drain failed");b.reset();
 }
 // Zero-latency external completion is legal: AR and its single R beat can
 // handshake on the same edge, releasing the booked owner exactly once.
 for(unsigned owner=0;owner<2;owner++){b.reset();b.d.m_ar_ready=0;b.book(owner,0);b.d.m_ar_ready=1;b.d.u_r_ready=3;b.beat(owner,true);b.step();b.d.m_r_valid=0;b.evaluate();b.ck(!b.owned[owner]&&!b.d.busy&&!b.d.protocol_error,"same-cycle AR/R completion");}
 // A rogue response while both clients own requests faults the router without
 // stealing either legal response stream or blocking their subsequent drain.
 b.reset();b.d.m_ar_ready=1;b.book(0,2);b.book(1,2);while(!b.issued[0]||!b.issued[1])b.step();b.beat(2,true);b.step();b.errors++;b.ck(b.d.protocol_error&&b.owned[0]&&b.owned[1],"rogue RID corrupted owned transactions");b.d.m_r_valid=0;b.drain();b.reset();
 std::printf("PASS: shared read requests=%u responses=%u quarantined=%u faults=%u concurrent_cycles=%u ARstalls=%u cycles=%u; independent owners, RID reorder, backpressure, reader-owned RRESP/early-late RLAST, irrevocable AR fault drain\n",b.requests,b.responses,b.drops,b.errors,b.dual,b.stalls,b.cycle);
}
