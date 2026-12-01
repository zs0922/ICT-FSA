#include "Vattention_metrics.h"
#include "verilated.h"
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <limits>

#ifndef TEST_COUNTER_WIDTH
#define TEST_COUNTER_WIDTH 64
#endif

// This test drives a deterministic observer trace, not an arithmetic model or
// a board workload. It checks exact counts and independently specified event
// offsets, including events deliberately placed on excluded boundary edges.
constexpr uint64_t absent = std::numeric_limits<uint64_t>::max();
constexpr uint64_t cap = absent >> (64-TEST_COUNTER_WIDTH);

struct Bench {
  Vattention_metrics d;
  unsigned cycles = 0;
  void check(bool ok, const char* message) {
    if (!ok) {
      std::fprintf(stderr,"FAIL attention_metrics width=%d edge=%u: %s\n",
                   TEST_COUNTER_WIDTH,cycles,message);
      std::exit(1);
    }
  }
  void equal(uint64_t actual, uint64_t expected, const char* message) {
    if (actual != expected) {
      std::fprintf(stderr,"FAIL attention_metrics width=%d edge=%u: %s: got %llu expected %llu\n",
        TEST_COUNTER_WIDTH,cycles,message,
        static_cast<unsigned long long>(actual),static_cast<unsigned long long>(expected));
      std::exit(1);
    }
  }
  void clear() {
    d.reset=0; d.start=0; d.stop=0; d.core_busy=0; d.core_error=0;
    d.desc_fire=0; d.done_fire=0; d.cmd_valid=0; d.cmd_ready=0; d.cmd_dot=0;
    d.ar_valid=0; d.ar_ready=0; d.ar_len=0; d.r_valid=0; d.r_ready=0;
    d.aw_valid=0; d.aw_ready=0; d.w_valid=0; d.w_ready=0; d.w_last=0;
    d.b_valid=0; d.b_ready=0; d.score_valid=0; d.score_ready=0; d.score_keep=0;
    d.weight_valid=0; d.weight_ready=0; d.value_valid=0; d.value_ready=0;
    d.numerator_valid=0; d.numerator_ready=0; d.out_valid=0; d.out_ready=0;
    d.perf_stage=0; d.perf_arith_active=0; d.perf_mac_issue=0; d.perf_mac_lanes=0;
    d.read_index=0;
  }
  void tick() {
    d.clk=0; d.eval(); d.clk=1; d.eval(); d.clk=0; d.eval(); ++cycles;
  }
  void reset() {
    clear(); d.reset=1; tick(); clear();
    check(!d.running && !d.snapshot_valid && !d.fault_seen && !d.partial && !d.overflow,
          "reset clears observer status");
    equal(d.epoch,0,"reset epoch");
  }
  void start() {
    clear(); d.start=1; tick(); clear();
    check(d.running && !d.snapshot_valid,"START opens an interval");
    equal(read(0),0,"active counter bank cannot be read");
  }
  void stop() {
    clear(); d.stop=1; tick(); clear();
    check(!d.running && d.snapshot_valid,"STOP freezes snapshot");
  }
  uint64_t read(unsigned index) {
    d.read_index=index; d.eval(); return d.read_value;
  }
  std::array<uint64_t,72> bank() {
    std::array<uint64_t,72> result{};
    for (unsigned i=0;i<72;++i) result[i]=read(i);
    return result;
  }
  void check_boundary(unsigned samples) {
    equal(read(71)-read(70)-1,samples,"global boundary ticks exclude START/STOP");
    equal(read(0),samples>cap?cap:samples,"elapsed sampled cycles");
  }
  void check_partitions(unsigned samples) {
    for (unsigned u=0;u<4;++u) {
      uint64_t total=0;
      for (unsigned c=0;c<7;++c) total+=read(28+u*7+c);
      equal(total,samples,"valid stage classes partition the sampled interval");
    }
    equal(read(1)+read(2),samples,"busy/idle partition");
  }
};

static void test_exact_trace(Bench& b) {
  b.reset();
  b.d.start=1; b.d.desc_fire=1; b.d.done_fire=1;
  b.d.cmd_valid=1; b.d.cmd_ready=1; b.d.cmd_dot=1;
  b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=0xffff;
  b.tick();
  for (unsigned sample=1;sample<=10;++sample) {
    b.clear(); b.d.core_busy=sample<=7;
    for (unsigned u=0;u<4;++u) b.d.perf_stage|=((sample-1+u)%7)<<(3*u);
    switch (sample) {
      case 1:
        b.d.desc_fire=1; b.d.cmd_valid=1; b.d.cmd_ready=1;
        b.d.ar_valid=1; b.d.ar_len=1; b.d.aw_valid=1; b.d.w_valid=1;
        b.d.score_valid=1; b.d.perf_arith_active=5; break;
      case 2:
        b.d.ar_valid=1; b.d.ar_ready=1; b.d.ar_len=1;
        b.d.aw_valid=1; b.d.aw_ready=1; b.d.w_valid=1; b.d.w_ready=1;
        b.d.cmd_valid=1; b.d.cmd_ready=1; b.d.cmd_dot=1;
        b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=0x000f;
        b.d.perf_mac_issue=1; b.d.perf_mac_lanes=4; b.d.perf_arith_active=15; break;
      case 3:
        b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1;
        b.d.cmd_valid=1; b.d.cmd_ready=1; b.d.cmd_dot=1;
        b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=0xffff;
        b.d.weight_valid=1; b.d.weight_ready=1;
        b.d.perf_mac_issue=1; b.d.perf_mac_lanes=16; b.d.perf_arith_active=15; break;
      case 4:
        b.d.r_valid=1; b.d.aw_valid=1; b.d.w_valid=1;
        b.d.value_valid=1; b.d.value_ready=1; b.d.weight_valid=1;
        b.d.perf_arith_active=4; break;
      case 5:
        b.d.ar_valid=1; b.d.ar_ready=1; b.d.r_valid=1; b.d.r_ready=1;
        b.d.aw_valid=1; b.d.aw_ready=1; b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1;
        b.d.b_valid=1; b.d.b_ready=1;
        b.d.cmd_valid=1; b.d.cmd_ready=1;
        b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=0;
        b.d.numerator_valid=1; b.d.numerator_ready=1; b.d.perf_arith_active=2; break;
      case 6:
        b.d.r_valid=1; b.d.r_ready=1; b.d.b_valid=1;
        b.d.out_valid=1; b.d.out_ready=1;
        b.d.perf_mac_issue=1; b.d.perf_mac_lanes=1; b.d.perf_arith_active=8; break;
      case 7:
        b.d.r_valid=1; b.d.r_ready=1; b.d.b_valid=1; b.d.b_ready=1;
        b.d.done_fire=1; b.d.cmd_valid=1; b.d.cmd_ready=1; b.d.cmd_dot=1;
        b.d.weight_valid=1; b.d.weight_ready=1; b.d.value_valid=1; b.d.value_ready=1; break;
      case 8:
        b.d.desc_fire=1; b.d.core_error=1; b.d.ar_valid=1;
        b.d.numerator_valid=1; b.d.numerator_ready=1; b.d.out_valid=1; b.d.out_ready=1; break;
      case 9:
        b.d.perf_mac_issue=1; b.d.perf_mac_lanes=0; b.d.perf_arith_active=1; break;
      case 10: b.d.done_fire=1; break;
    }
    b.tick();
    b.equal(b.read(0),0,"active reads stay hidden throughout interval");
  }
  b.clear(); b.d.stop=1; b.d.desc_fire=1; b.d.done_fire=1;
  b.d.cmd_valid=1; b.d.cmd_ready=1; b.d.cmd_dot=1;
  b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=0xffff;
  b.tick(); b.clear();
  const std::array<uint64_t,28> expected = {
    10,7,3,2,2,1,2,3,2,3,2,1,1,2,3,2,2,2,1,3,2,2,2,2,20,21,64,4
  };
  for (unsigned i=0;i<expected.size();++i) {
    char label[64]; std::snprintf(label,sizeof(label),"exact trace counter %u",i);
    b.equal(b.read(i),expected[i],label);
  }
  for (unsigned u=0;u<4;++u)
    for (unsigned c=0;c<7;++c)
      b.equal(b.read(28+7*u+c),1+unsigned(c>=u&&c<u+3),"known phase histogram");
  const unsigned arith[]={4,3,4,3};
  for (unsigned u=0;u<4;++u) b.equal(b.read(56+u),arith[u],"arithmetic active cycles");
  const unsigned timestamps[]={1,10,2,3,5,6,7,7,2,7};
  for (unsigned i=0;i<10;++i) b.equal(b.read(60+i),timestamps[i],"known relative timestamp");
  b.check_boundary(10); b.check_partitions(10);
  b.check(b.d.fault_seen && b.d.partial && !b.d.overflow,
          "fault sampled, excluded boundary activity marks interval partial");
  b.equal(b.d.epoch,1,"first epoch");
  b.equal(b.read(127),0,"invalid index returns zero");
  const auto snapshot=b.bank();
  // Future work cannot alter this frozen single bank, even while busy.
  for (unsigned i=0;i<5;++i) {
    b.clear(); b.d.core_busy=1; b.d.core_error=1; b.d.desc_fire=1;
    b.d.perf_mac_issue=1; b.d.perf_mac_lanes=16; b.tick();
  }
  b.check(b.bank()==snapshot,"snapshot freezes all 72 words");
  b.check(b.d.partial,"post-STOP activity does not mutate snapshot metadata");
  b.start(); b.stop(); b.check_boundary(0);
  b.equal(b.d.epoch,2,"restart increments epoch");
  b.check(!b.d.fault_seen && !b.d.partial && !b.d.overflow,"restart clears epoch status");
  for (unsigned i=0;i<60;++i) b.equal(b.read(i),0,"empty interval counters cleared");
  for (unsigned i=60;i<70;++i) b.equal(b.read(i),absent,"empty interval absent events");
}

static void test_boundaries_and_memory(Bench& b) {
  b.reset(); b.start();
  b.d.core_busy=1; b.tick(); b.tick();
  b.d.stop=1; b.tick(); b.clear();
  b.check(b.d.partial && b.d.snapshot_valid && !b.d.running,"busy STOP is partial, not cancellation");
  b.check_boundary(2);
  b.d.start=1; b.d.core_busy=1; b.tick(); b.stop();
  b.check(b.d.partial,"busy START also marks partial");

  b.reset();
  // AR and AW/WLAST precede START. Their tracking must not be reset by it.
  b.d.ar_valid=1; b.d.ar_ready=1; b.d.ar_len=1;
  b.d.aw_valid=1; b.d.aw_ready=1; b.tick();
  b.clear(); b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1; b.tick();
  b.start(); b.tick(); // sample 1: two read beats and one response outstanding
  b.clear(); b.d.r_valid=1; b.d.r_ready=1; b.d.b_valid=1; b.d.b_ready=1; b.tick();
  b.clear(); b.d.r_valid=1; b.d.r_ready=1; b.tick(); b.stop();
  b.check_boundary(3); b.check_partitions(3);
  b.check(b.d.partial && !b.d.fault_seen,"cross-boundary transfers are partial but legal");
  b.equal(b.read(8),0,"AR outside interval excluded");
  b.equal(b.read(9),2,"R inside interval counted");
  b.equal(b.read(11),1,"pending reads tracked across START");
  b.equal(b.read(13),0,"AW outside interval excluded");
  b.equal(b.read(14),0,"W outside interval excluded");
  b.equal(b.read(15),1,"B inside interval counted");
  b.equal(b.read(18),1,"pending WLAST tracked across START");
  b.equal(b.read(66),3,"last R offset"); b.equal(b.read(67),2,"last B offset");

  b.start();
  b.d.ar_valid=1; b.d.ar_ready=1; b.d.r_valid=1; b.d.r_ready=1;
  b.d.aw_valid=1; b.d.aw_ready=1; b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1;
  b.d.b_valid=1; b.d.b_ready=1; b.tick();
  b.clear(); b.tick(); b.stop();
  b.check(!b.d.partial && !b.d.fault_seen,"same-edge request/response nets without underflow");
  b.equal(b.read(11),0,"same-edge read leaves no false pending gap");
  b.equal(b.read(18),0,"same-edge write leaves no false pending gap");
  for (unsigned index: {8u,9u,13u,14u,15u}) b.equal(b.read(index),1,"same-edge channel fire");

  // W may precede AW. Response-gap counts the observed WLAST-to-B condition.
  b.start(); b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1; b.tick();
  b.clear(); b.tick();
  b.clear(); b.d.aw_valid=1; b.d.aw_ready=1; b.tick();
  b.clear(); b.d.b_valid=1; b.d.b_ready=1; b.tick(); b.stop();
  b.check(!b.d.partial && !b.d.fault_seen,"W-before-AW legal ordering");
  b.equal(b.read(18),2,"response gap can include waiting for AW");

  // Work accepted on STOP is outside the measurement but stays tracked.
  b.start(); b.clear(); b.d.stop=1; b.d.ar_valid=1; b.d.ar_ready=1; b.tick();
  b.equal(b.read(8),0,"STOP-edge AR excluded");
  b.check(b.d.partial,"STOP-edge new AR marks excluded boundary activity");
  b.start(); b.d.r_valid=1; b.d.r_ready=1; b.tick(); b.stop();
  b.check(b.d.partial && !b.d.fault_seen,"STOP-edge AR survives into next interval tracker");
  b.equal(b.read(9),1,"next-epoch R counted");

  // START-edge requests are not yet reflected in pre-edge outstanding counts.
  // They are excluded from counters but MUST mark the epoch partial when their
  // responses fall inside it, even if the caller reports the core idle.
  b.reset(); b.d.start=1; b.d.ar_valid=1; b.d.ar_ready=1; b.tick();
  b.clear(); b.d.r_valid=1; b.d.r_ready=1; b.tick(); b.stop();
  b.check_boundary(1);
  b.check(b.d.partial && !b.d.fault_seen,"START-edge AR marks partial before tracker update");
  b.equal(b.read(8),0,"START-edge AR excluded from counter");
  b.equal(b.read(9),1,"response to START-edge AR counted");
  b.reset(); b.d.start=1; b.d.aw_valid=1; b.d.aw_ready=1;
  b.d.w_valid=1; b.d.w_ready=1; b.d.w_last=1; b.tick();
  b.clear(); b.d.b_valid=1; b.d.b_ready=1; b.tick(); b.stop();
  b.check(b.d.partial && !b.d.fault_seen,"START-edge AW/WLAST marks partial");
  b.equal(b.read(13),0,"START-edge AW excluded");
  b.equal(b.read(14),0,"START-edge W excluded");
  b.equal(b.read(15),1,"response to START-edge write counted");
  b.reset(); b.d.start=1; b.d.ar_valid=1; b.tick();
  b.clear(); b.tick(); b.stop();
  b.check(b.d.partial,"stalled request on START still marks boundary activity");
  b.equal(b.read(10),0,"START-edge channel stall excluded");
}

static void test_faults(Bench& b) {
  b.reset(); b.start(); b.d.perf_stage=7u<<6; b.tick(); b.stop();
  b.check(b.d.fault_seen,"invalid phase encoding recorded");
  uint64_t invalid_sum=0;
  for (unsigned c=0;c<7;++c) invalid_sum+=b.read(42+c);
  b.equal(invalid_sum,0,"invalid phase does not masquerade as a valid class");
  b.equal(b.read(28),1,"other unit phase remains valid");
  b.start(); b.d.perf_mac_issue=1; b.d.perf_mac_lanes=17; b.tick(); b.stop();
  b.check(b.d.fault_seen,"invalid useful lane count recorded");

  b.reset(); b.start(); b.d.start=1; b.tick(); b.stop();
  b.equal(b.d.epoch,1,"START while running cannot clear interval");
  b.check_boundary(1); b.check(b.d.fault_seen,"invalid START recorded");
  b.reset(); b.d.start=1; b.d.stop=1; b.tick();
  b.check(!b.d.running && !b.d.snapshot_valid && b.d.fault_seen,"simultaneous command rejected");
  b.equal(b.d.epoch,0,"invalid simultaneous command cannot create epoch");

  b.reset(); b.d.r_valid=1; b.d.r_ready=1; b.tick();
  b.start(); b.tick(); b.stop();
  b.check(b.d.fault_seen,"orphan response outside epoch invalidates tracker history");
  b.equal(b.read(11),0,"orphan R does not underflow into a huge pending count");
  b.reset(); b.start(); b.d.b_valid=1; b.d.b_ready=1; b.tick();
  b.clear(); b.tick(); b.stop();
  b.check(b.d.fault_seen,"orphan write response recorded");
  b.equal(b.read(18),0,"orphan B does not underflow");
  b.reset(); b.start(); b.tick(); b.stop();
  b.check(!b.d.fault_seen,"reset restores tracking validity");
  b.start(); b.clear(); b.d.stop=1; b.d.core_error=1; b.tick();
  b.check(b.d.partial && b.d.fault_seen,"error STOP records incomplete/error boundary");
  b.equal(b.read(5),0,"STOP-edge error not counted as sampled cycle");
}

static void test_saturation(Bench& b) {
  b.reset(); b.start();
  for (unsigned sample=1;sample<=300;++sample) {
    b.clear();
    if (sample<=20) { b.d.perf_mac_issue=1; b.d.perf_mac_lanes=16; }
    if (sample==280) { b.d.score_valid=1; b.d.score_ready=1; b.d.score_keep=1; }
    b.tick();
  }
  b.stop(); b.check_boundary(300);
  b.equal(b.read(25),320>cap?cap:320,"multi-lane increment saturates without wrap");
  b.equal(b.read(26),320>cap?cap:320,"slot increment saturates without wrap");
  b.equal(b.read(27),20,"non-saturated companion counter remains exact");
  b.equal(b.read(62),280,"timestamps remain 64-bit in narrow-counter test");
  b.check(bool(b.d.overflow)==(TEST_COUNTER_WIDTH<9),"sticky saturation flag");
  b.start(); b.tick(); b.stop();
  b.check(!b.d.overflow,"new epoch clears saturation flag");
  b.equal(b.read(0),1,"new epoch exact count after saturation");
}

int main(int argc, char** argv) {
  Verilated::commandArgs(argc,argv);
  Bench b;
  test_exact_trace(b);
  test_boundaries_and_memory(b);
  test_faults(b);
  test_saturation(b);
  std::printf("PASS: attention_metrics width=%d exact counts, phase partitions, timestamps, "
              "memory ordering, freeze/restart/reset, partial/fault and saturation (%u edges)\n",
              TEST_COUNTER_WIDTH,b.cycles);
  return 0;
}
