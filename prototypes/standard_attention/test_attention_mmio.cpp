#include "Vattention_mmio.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <random>
struct Bench {
 Vattention_mmio d;std::mt19937 rng{155009};unsigned cycle=0,writes=0,reads=0,starts=0,rejects=0,bstalls=0,rstalls=0;
 unsigned metricStarts=0,metricStops=0; bool bh=false,rh=false;unsigned oldB=0,oldRResp=0;uint32_t oldR=0;
 std::array<uint32_t,26> words{};
 void ck(bool x,const char*s){if(!x){std::fprintf(stderr,"FAIL MMIO %s cycle=%u\n",s,cycle);std::exit(1);}}
 void eval(){d.clk=0;d.eval();}
 void step(){eval();if(bh)ck(d.s_b_valid&&d.s_b_resp==oldB,"B unstable under backpressure");if(rh)ck(d.s_r_valid&&d.s_r_resp==oldRResp&&d.s_r_data==oldR,"R unstable under backpressure");bh=d.s_b_valid&&!d.s_b_ready;oldB=d.s_b_resp;rh=d.s_r_valid&&!d.s_r_ready;oldRResp=d.s_r_resp;oldR=d.s_r_data;if(bh)bstalls++;if(rh)rstalls++;if(d.metrics_start)metricStarts++;if(d.metrics_stop)metricStops++;if(d.desc_valid&&d.desc_ready)starts++;d.clk=1;d.eval();d.clk=0;d.eval();cycle++;}
 void reset(){d.reset=1;d.s_aw_valid=d.s_w_valid=d.s_ar_valid=0;d.s_b_ready=d.s_r_ready=0;d.desc_ready=0;d.core_busy=d.core_error=d.core_done=0;d.core_done_job_id=0;d.metrics_running=d.metrics_valid=d.metrics_overflow=d.metrics_fault=d.metrics_partial=0;d.metrics_value=0;d.metrics_epoch=0;bh=rh=false;for(unsigned i=0;i<3;i++)step();d.reset=0;eval();ck(!d.desc_valid&&!d.s_b_valid&&!d.s_r_valid,"reset pending bus");words={};}
 unsigned write(unsigned address,uint32_t data,unsigned strb=15,unsigned order=0){
  d.s_aw_address=address;d.s_w_data=data;d.s_w_strb=strb;d.s_b_ready=0;
  bool aw=false,w=false;unsigned n=0;for(;;){d.s_aw_valid=!aw&&(order!=2||n>=5);d.s_w_valid=!w&&(order!=1||n>=5);eval();bool a=d.s_aw_valid&&d.s_aw_ready,b=d.s_w_valid&&d.s_w_ready;step();aw|=a;w|=b;if(aw&&w)break;ck(++n<100,"AW/W timeout");}
  d.s_aw_valid=d.s_w_valid=0;for(n=0;!d.s_b_valid;n++){step();ck(n<100,"B timeout");}
  unsigned resp=d.s_b_resp;for(n=0;n<4;n++)step();d.s_b_ready=1;step();d.s_b_ready=0;writes++;if(resp)rejects++;return resp;
 }
 uint32_t read(unsigned addr,unsigned expected=0){d.s_ar_address=addr;d.s_ar_valid=1;d.s_r_ready=0;unsigned n=0;for(;;){eval();bool a=d.s_ar_ready;step();if(a)break;ck(++n<100,"AR timeout");}d.s_ar_valid=0;for(n=0;!d.s_r_valid;n++){step();ck(n<100,"R timeout");}uint32_t data=d.s_r_data;ck(d.s_r_resp==expected,"read response mismatch");for(n=0;n<4;n++)step();d.s_r_ready=1;step();d.s_r_ready=0;reads++;return data;}
 void load(unsigned job=73){words={};words[0]=128;words[1]=64;words[2]=7;words[3]=0;words[4]=16;words[5]=0;words[6]=16;words[7]=0x1000;words[8]=1;words[9]=0x10000;words[10]=1;words[11]=0x20000;words[12]=1;words[13]=0;words[14]=1;words[15]=0x100000;words[16]=1;words[17]=0x9abcdef0;words[18]=0x12345678;words[19]=job;words[20]=91;for(unsigned i=0;i<26;i++)ck(write(0x80+4*i,words[i],15,i%3)==0,"shadow load rejected");}
 uint64_t wide(unsigned i){return uint64_t(words[i])|(uint64_t(words[i+1])<<32);}
 void snapshot(){ck(d.desc_valid,"missing pending descriptor");ck(d.head_dim==words[0]&&d.value_dim==words[1],"dimension snapshot");ck(d.fresh==bool(words[2]&1)&&d.last_tile==bool(words[2]&2)&&d.causal==bool(words[2]&4),"flag snapshot");ck(d.query_base==words[3]&&d.query_end==words[4]&&d.key_base==words[5]&&d.kv_length==words[6],"index snapshot");ck(d.qk_address==wide(7)&&d.value_address==wide(9)&&d.output_address==wide(11)&&d.memory_base==wide(13)&&d.memory_limit==wide(15)&&d.q_identity==wide(17),"64bit snapshot packing");ck(d.job_id==words[19]&&d.context_id==words[20],"identity snapshot");}
 void start(){unsigned n=starts;ck(write(12,1)==0,"START failed");snapshot();ck(starts==n,"descriptor handshook despite backpressure");ck(read(16)==words[19],"submitted job id");ck((read(8)&3)==3,"pending status");}
 void accept(){snapshot();if(starts==0){
  std::array<uint32_t,26> actual{};actual[0]=d.head_dim;actual[1]=d.value_dim;actual[2]=d.fresh|(d.last_tile<<1)|(d.causal<<2);actual[3]=d.query_base;actual[4]=d.query_end;actual[5]=d.key_base;actual[6]=d.kv_length;
  uint64_t fields[]={d.qk_address,d.value_address,d.output_address,d.memory_base,d.memory_limit,d.q_identity};for(unsigned i=0;i<6;i++){actual[7+i*2]=fields[i];actual[8+i*2]=fields[i]>>32;}actual[19]=d.job_id;actual[20]=d.context_id;
  FILE*f=std::fopen("descriptor-snapshot.bin","wb");ck(f,"snapshot file");for(auto x:actual){unsigned char b[4]={uint8_t(x),uint8_t(x>>8),uint8_t(x>>16),uint8_t(x>>24)};ck(std::fwrite(b,1,4,f)==4,"snapshot write");}std::fclose(f);
 }d.desc_ready=1;step();d.desc_ready=0;ck(!d.desc_valid,"descriptor repeated");d.core_busy=1;}

 void done(){d.core_busy=0;d.core_done=1;d.core_done_job_id=words[19];step();d.core_done=0;ck((read(8)&15)==4,"done status");ck(read(20)==words[19],"completion id");}
};
int main(){Bench b;b.reset();b.ck(b.read(0)==0x53413031&&b.read(4)==1,"cap/version");b.ck(b.read(8)==0,"idle status");
 // MET1 control/read protocol: simulated observer status, no hardware cancel.
 b.ck(b.read(0x20)==0x4d455431&&b.read(0x24)==1&&b.read(0x3c)==72,"MET1 capability");
 b.read(0x34,2);b.read(0x38,2);
 b.ck(b.write(0x30,71)==0&&b.read(0x30)==71,"metrics index");
 b.ck(b.write(0x30,72)==2&&b.read(0x30)==71,"index overflow");
 b.ck(b.write(0x30,0,7)==2&&b.write(0x2c,1,7)==2,"partial metrics write");
 b.ck(b.write(0x2c,0)==2&&b.write(0x2c,2)==2,"invalid/stopped STOP");
 b.d.core_busy=1;b.ck(b.write(0x2c,1)==2,"busy metrics START");b.d.core_busy=0;
 unsigned starts=b.metricStarts;b.ck(b.write(0x2c,1,15,2)==0&&b.metricStarts==starts+1,"START paired commit once");
 b.d.metrics_running=1;b.d.metrics_epoch=7;
 b.ck(b.read(0x28)==1&&b.read(0x40)==7&&b.write(0x2c,1)==2,"running START rejection");
 b.read(0x34,2);
 unsigned stops=b.metricStops;b.d.core_busy=1;
 b.ck(b.write(0x2c,2,15,1)==0&&b.metricStops==stops+1,"STOP allowed while busy, once");
 b.d.core_busy=0;b.d.metrics_running=0;b.d.metrics_valid=1;
 b.d.metrics_value=0xfedcba9876543210ULL;
 b.ck(b.read(0x34)==0x76543210&&b.read(0x38)==0xfedcba98,"64-bit frozen bank read");
 b.d.metrics_overflow=b.d.metrics_fault=b.d.metrics_partial=1;
 b.ck(b.read(0x28)==30,"invalid snapshot flags");b.reset();
 // Every byte lane updates independently; zero strobe is a successful no-op.
 uint32_t expected=0;for(unsigned lane=0;lane<4;lane++){uint32_t value=0xa5b6c7d8;b.ck(b.write(0x80,value,1u<<lane,lane%3)==0,"WSTRB write");expected=(expected&~(255u<<(lane*8)))|(value&(255u<<(lane*8)));b.ck(b.read(0x80)==expected,"WSTRB byte merge");}b.ck(b.write(0x80,0,0)==0&&b.read(0x80)==expected,"zero strobe");
 for(unsigned addr:{0u,4u,8u,16u,20u,24u,28u,0x7cu,0xe8u,0xffu,0x81u})b.ck(b.write(addr,1)==2,"illegal write accepted");
 b.ck(b.read(12)==0,"CTRL read zero");
 for(unsigned addr:{28u,0x7cu,0xe8u,0xffu,0x81u})b.read(addr,2);
 for(unsigned cmd:{0u,3u,4u,0xffffffffu})b.ck(b.write(12,cmd)==2,"invalid CTRL command");for(unsigned strobe:{0u,1u,7u})b.ck(b.write(12,1,strobe)==2,"partial CTRL strobe");
 // Reserved bits are writable/readable shadow but must fail START before any
 // descriptor; restoring each word permits the later valid transaction.
 b.load();for(unsigned i:{0u,1u,2u,21u,22u,23u,24u,25u}){uint32_t old=b.words[i],bad=old|(i==2?8u:i<2?256u:1u);b.ck(b.write(0x80+4*i,bad)==0,"reserved fixture write");b.ck(b.write(12,1)==2&&!b.d.desc_valid,"reserved START not rejected");b.ck(b.write(0x80+4*i,old)==0,"reserved restore");}
 b.start();for(unsigned n=0;n<5;n++){b.snapshot();b.step();}
 b.ck(b.write(0x80,16)==2,"pending shadow write accepted");b.ck(b.write(12,1)==2,"pending START accepted");b.snapshot();b.accept();b.ck(b.write(0x80,16)==2&&b.write(12,1)==2,"active modification accepted");b.ck(b.read(8)&1,"active busy missing");b.done();b.ck(b.write(12,1)==2&&b.write(0x80,16)==2,"unacked completion overwritten");b.ck(b.write(12,2)==0&&b.read(8)==0,"ACK failed");
 // Reuse exactly the same job ID after ACK: no implicit uniqueness constraint.
 b.start();b.accept();b.done();b.ck(b.write(12,2)==0,"repeat ACK");
 // External busy is sufficient to reject START even without local activity.
 b.d.core_busy=1;b.ck(b.write(12,1)==2,"external busy ignored");b.d.core_busy=0;
 // Unexpected completion and wrong completion identity are distinct faults.
 b.reset();b.d.core_done=1;b.d.core_done_job_id=123;b.step();b.d.core_done=0;b.ck((b.read(8)&8)&&b.read(24)==2,"unexpected completion diagnosis");b.ck(b.write(12,2)==2&&(b.read(8)&8),"ACK cleared unexpected fault");
 b.reset();b.load();b.start();b.accept();b.d.core_busy=0;b.d.core_done=1;b.d.core_done_job_id=74;b.step();b.d.core_done=0;b.ck((b.read(8)&8)&&!(b.read(8)&4)&&b.read(24)==3,"wrong completion ID diagnosis");
 // Core error wins over completion and remains sticky despite core deassertion.
 b.reset();b.load();b.start();b.accept();b.d.core_done=1;b.d.core_done_job_id=73;b.d.core_error=1;b.step();b.d.core_done=0;b.ck((b.read(8)&8)&&!(b.read(8)&4)&&b.read(24)==1,"core error not priority over done");b.ck(b.write(12,2)==2&&(b.read(8)&8),"ACK cleared live core error");b.d.core_error=0;b.ck(b.write(12,2)==2&&(b.read(8)&8)&&b.write(12,1)==2,"ACK cleared sticky core error");
 // A descriptor already promised on valid cannot be retracted by a later
 // core fault; ownership remains locked while its payload drains unchanged.
 b.reset();b.load();b.start();b.d.core_error=1;b.step();for(unsigned i=0;i<8;i++){b.snapshot();b.step();}b.ck(b.write(0x80,16)==2,"fault pending shadow modified");b.accept();b.d.core_error=0;b.ck((b.read(8)&8)&&b.write(12,2)==2,"pending fault cleared on acceptance");
 // A zero-latency core can complete on the exact descriptor handshake edge.
 b.reset();b.load();b.start();b.d.desc_ready=1;b.d.core_done=1;b.d.core_done_job_id=73;b.step();b.d.desc_ready=0;b.d.core_done=0;b.ck(b.read(8)==4&&b.read(20)==73,"same-cycle descriptor completion");b.ck(b.write(12,2)==0,"zero-latency ACK");
 auto commitCollision=[&](unsigned command,bool error){
  b.d.s_aw_address=12;b.d.s_w_data=command;b.d.s_w_strb=15;b.d.s_aw_valid=b.d.s_w_valid=1;b.d.s_b_ready=0;b.eval();b.ck(b.d.s_aw_ready&&b.d.s_w_ready,"collision bus not empty");b.step();b.d.s_aw_valid=b.d.s_w_valid=0;
  b.d.core_error=error;b.d.core_done=1;b.d.core_done_job_id=73;b.step();b.d.core_done=0;b.ck(b.d.s_b_valid&&b.d.s_b_resp==2,"colliding control write not rejected");for(unsigned i=0;i<4;i++)b.step();b.d.s_b_ready=1;b.step();b.d.s_b_ready=0;b.writes++;b.rejects++;
 };
 // A START bus commit is not a descriptor handshake: unsolicited done must
 // reject START and leave no pending descriptor, with unexpected-done cause.
 b.reset();b.load();commitCollision(1,false);b.ck(!b.d.desc_valid&&(b.read(8)&8)&&b.read(24)==2,"START/done collision false launch");
 // ACK cannot erase an error arriving on the same edge as that ACK commit.
 b.reset();b.load();b.start();b.accept();b.done();commitCollision(2,true);b.ck((b.read(8)&8)&&b.read(24)==1,"ACK/error collision lost fault");b.d.core_error=0;
 b.reset();b.ck(b.read(8)==0,"quiescent reset recovery");b.load(88);b.start();b.accept();b.done();b.ck(b.write(12,2)==0,"final ACK");
 std::printf("PASS: AXI-Lite control frontend writes=%u reads=%u rejected_writes=%u descriptor_handshakes=%u Bstall=%u Rstall=%u cycles=%u; AW/W independent, WSTRB, descriptor snapshot, busy guards, sticky error and identity; simulated core contract, not arithmetic\n",b.writes,b.reads,b.rejects,b.starts,b.bstalls,b.rstalls,b.cycle);
}
