#include "VAXI4Xbar.h"
#include "verilated.h"
#include <cassert>
#include <cstdio>
#include <deque>
#include <array>
VAXI4Xbar d;
#define I(m,f) ((m)?d.auto_anon_in_1_##f:d.auto_anon_in_0_##f)
#define O(f) d.auto_anon_out_##f
void edge(){d.clock=1;d.eval();d.clock=0;d.eval();}
unsigned pattern(int round,int m,int beat,int lane){return 0x12340000u+round*1024+m*256+beat*8+lane;}
struct Tx {int m,id,len,echo,beat=0;};
unsigned cycles=0,readbeats=0,writebeats=0,rs=0,bs=0,contend=0;
void reset(){
 for(int m=0;m<2;m++){I(m,ar_valid)=I(m,aw_valid)=I(m,w_valid)=0;I(m,r_ready)=I(m,b_ready)=0;}
 O(r_valid)=O(b_valid)=O(ar_ready)=O(aw_ready)=O(w_ready)=0;
 d.reset=1;for(int n=0;n<5;n++)edge();d.reset=0;edge();
 assert(!I(0,b_valid)&&!I(1,b_valid)&&!I(0,r_valid)&&!I(1,r_valid));
}
void roundtest(int round){
 int len[2]={round%4+1,(round+2)%4+1},id[2]={round%16,round%4};
 bool ar[2]={},aw[2]={},b[2]={};int wb[2]={},rb[2]={};
 std::deque<Tx> reads,writes,replies;Tx r{},bt{};bool rh=false,bh=false;
 bool completed=false;
 for(int c=0;c<1000;c++,cycles++){
  for(int m=0;m<2;m++){
   I(m,ar_valid)=!ar[m];I(m,aw_valid)=!aw[m];I(m,w_valid)=wb[m]<len[m];
   I(m,ar_bits_addr)=0x1000+m*0x100;I(m,aw_bits_addr)=0x2000+m*0x100;
   I(m,ar_bits_id)=I(m,aw_bits_id)=id[m];I(m,ar_bits_len)=I(m,aw_bits_len)=len[m]-1;
   I(m,ar_bits_size)=I(m,aw_bits_size)=5;I(m,ar_bits_burst)=I(m,aw_bits_burst)=1;
   I(m,w_bits_last)=wb[m]==len[m]-1;I(m,w_bits_strb)=0xffffffff;
   for(int l=0;l<8;l++)I(m,w_bits_data)[l]=pattern(round,m,wb[m],l);
   I(m,r_ready)=(c+m)%5>=2;I(m,b_ready)=(c+m)%7>=3;
  }
  d.auto_anon_in_0_ar_bits_echo_real_last=d.auto_anon_in_0_aw_bits_echo_real_last=round%2;
  // Hold responses stable once offered; pick last queued owner to reorder IDs.
  if(!rh&&!reads.empty()&&c>8){r=reads.back();reads.pop_back();rh=true;}
  if(!bh&&!replies.empty()&&c>20){bt=replies.back();replies.pop_back();bh=true;}
  O(ar_ready)=c%4!=0;O(aw_ready)=c%3!=0;O(w_ready)=!writes.empty()&&c%4>=2;
  O(r_valid)=rh;O(r_bits_id)=r.id;O(r_bits_last)=r.beat==r.len-1;O(r_bits_resp)=round%9==0?2:0;O(r_bits_echo_real_last)=r.echo;
  for(int l=0;l<8;l++)O(r_bits_data)[l]=pattern(round,r.m,r.beat,l);
  O(b_valid)=bh;O(b_bits_id)=bt.id;O(b_bits_resp)=round%11==0?2:0;O(b_bits_echo_real_last)=bt.echo;
  d.eval();
  if(I(0,ar_valid)&&I(1,ar_valid))contend++;
  for(int m=0;m<2;m++){
   if(I(m,ar_valid)&&I(m,ar_ready)){assert(!ar[m]);ar[m]=true;}
   if(I(m,aw_valid)&&I(m,aw_ready)){assert(!aw[m]);aw[m]=true;}
   if(I(m,w_valid)&&I(m,w_ready))wb[m]++;
   if(I(m,r_valid)){
    assert(rh&&m==r.m&&I(m,r_bits_id)==id[m]);assert(I(m,r_bits_last)==(rb[m]==len[m]-1));
    assert(I(m,r_bits_resp)==(round%9==0?2:0));
    for(int l=0;l<8;l++)assert(I(m,r_bits_data)[l]==pattern(round,m,rb[m],l));
    if(m==0)assert(d.auto_anon_in_0_r_bits_echo_real_last==round%2);
    if(I(m,r_ready)){rb[m]++;readbeats++;}else rs++;
   }
   if(I(m,b_valid)){
    assert(bh&&m==bt.m&&!b[m]&&I(m,b_bits_id)==id[m]);assert(I(m,b_bits_resp)==(round%11==0?2:0));
    if(m==0)assert(d.auto_anon_in_0_b_bits_echo_real_last==round%2);
    if(I(m,b_ready))b[m]=true;else bs++;
   }
  }
  if(O(ar_valid)&&O(ar_ready)){
   int m=(O(ar_bits_addr)-0x1000)/0x100;assert(m==0||m==1);
   assert(O(ar_bits_id)==(m?16:0)+id[m]);assert(O(ar_bits_len)==len[m]-1&&O(ar_bits_size)==5&&O(ar_bits_burst)==1);
   reads.push_back({m,int(O(ar_bits_id)),len[m],int(O(ar_bits_echo_real_last)),0});
  }
  if(O(aw_valid)&&O(aw_ready)){
   int m=(O(aw_bits_addr)-0x2000)/0x100;assert(m==0||m==1);
   assert(O(aw_bits_id)==(m?16:0)+id[m]);assert(O(aw_bits_len)==len[m]-1&&O(aw_bits_size)==5&&O(aw_bits_burst)==1);
   writes.push_back({m,int(O(aw_bits_id)),len[m],int(O(aw_bits_echo_real_last)),0});
  }
  if(O(w_valid)&&O(w_ready)){
   assert(!writes.empty());auto &t=writes.front();
   for(int l=0;l<8;l++)assert(O(w_bits_data)[l]==pattern(round,t.m,t.beat,l));
   assert(O(w_bits_strb)==0xffffffff&&O(w_bits_last)==(t.beat==t.len-1));
   t.beat++;writebeats++;if(t.beat==t.len){replies.push_back(t);writes.pop_front();}
  }
  bool rf=O(r_valid)&&O(r_ready),bf=O(b_valid)&&O(b_ready);
  edge();if(rf){r.beat++;if(r.beat==r.len)rh=false;}if(bf)bh=false;
  if(b[0]&&b[1]&&rb[0]==len[0]&&rb[1]==len[1]){assert(reads.empty()&&writes.empty()&&replies.empty()&&!rh&&!bh);completed=true;break;}
 }
 assert(completed);
}
void reset_queued_write(){
 // Coordinate reset with the synthetic slave: discard its accepted AW too.
 // This is not a promise that resetting only the xbar can cancel real HBM IO.
 for(int m=0;m<2;m++){I(m,ar_valid)=I(m,aw_valid)=I(m,w_valid)=0;}
 O(r_valid)=O(b_valid)=0;O(aw_ready)=1;O(w_ready)=0;
 I(0,aw_valid)=1;I(0,aw_bits_id)=7;I(0,aw_bits_addr)=0x8000;
 I(0,aw_bits_len)=3;I(0,aw_bits_size)=5;I(0,aw_bits_burst)=1;
 bool accepted=false;
 for(int c=0;c<30;c++){
  d.eval();bool fire=O(aw_valid)&&O(aw_ready);edge();
  if(fire){accepted=true;break;}
 }
 assert(accepted);reset();
}
int main(int argc,char**argv){Verilated::commandArgs(argc,argv);reset();
 for(int n=0;n<64;n++){roundtest(n);if(n==31)reset_queued_write();}
 assert(rs&&bs&&contend);
 printf("PASS: generated NM37 AXI4Xbar: 128 reads, 128 writes, Rbeats=%u Wbeats=%u Rstall=%u Bstall=%u contention_cycles=%u cycles=%u; local IDs XDMA0..15 attention0..3, merged IDs0..19, reordered-owner responses, burst1..4, error/echo propagation, initial reset and coordinated queued-AW reset\n",readbeats,writebeats,rs,bs,contend,cycles);
}
