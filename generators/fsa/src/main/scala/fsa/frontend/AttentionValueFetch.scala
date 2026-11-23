package fsa.frontend

import chisel3._
import chisel3.util._

/** Optional standalone V-tile reader; not instantiated by the legacy frontend.
  * Packed layout: [value feature][16 FP32 key values], little-endian.
  * Buffer a complete tile before emitting anything. One outstanding INCR burst,
  * <=16 beats, never across 4KiB. No cancellation: a pending AR is irrevocable.
  * Errors drain an accepted burst through RLAST and poison the session. A missing
  * RLAST can therefore remain busy forever; reset requires bus-wide quiescence.
  */
class AttentionValueFetch(val addrBits: Int = 64, val dataBits: Int = 64) extends Module {
  require(addrBits >= 32)
  require(Set(64,256,512).contains(dataBits))
  private val beatBytes=dataBits/8
  private val beatsPerFeature=512/dataBits
  private val maxBeats=128*beatsPerFeature
  private val indexBits=log2Ceil(maxBeats)
  private val countBits=indexBits+1
  val io=IO(new Bundle {
    val start=Flipped(Decoupled(new Bundle {
      val address=UInt(addrBits.W);val valueDim=UInt(8.W)
    }))
    val ar=Decoupled(new Bundle {
      val address=UInt(addrBits.W);val len=UInt(8.W)
      val size=UInt(3.W);val burst=UInt(2.W)
    })
    val r=Flipped(Decoupled(new Bundle {
      val data=UInt(dataBits.W);val resp=UInt(2.W);val last=Bool()
    }))
    val out=Decoupled(new Bundle {val data=UInt(512.W);val index=UInt(7.W)})
    val busy=Output(Bool());val done=Output(Bool());val error=Output(Bool())
  })
  val idle :: issue :: receive :: drain :: emit :: fault :: Nil=Enum(6)
  val state=RegInit(idle)
  val error=RegInit(false.B);val done=RegInit(false.B)
  val address=RegInit(0.U(addrBits.W))
  val remaining=RegInit(0.U(countBits.W))
  val responseLeft=RegInit(0.U(5.W))
  val received=RegInit(0.U(indexBits.W))
  val dim=RegInit(0.U(8.W));val feature=RegInit(0.U(7.W))
  val memory=Mem(maxBeats,UInt(dataBits.W))
  val pageBeats=(4096.U(13.W)-address(11,0)) >> log2Ceil(beatBytes)
  val capped=Mux(remaining<16.U,remaining,16.U)
  val burstBeats=Mux(pageBeats<capped,pageBeats,capped)
  io.start.ready:=state===idle && !error
  io.ar.valid:=state===issue
  io.ar.bits.address:=address;io.ar.bits.len:=burstBeats-1.U
  io.ar.bits.size:=log2Ceil(beatBytes).U;io.ar.bits.burst:=1.U
  io.r.ready:=state===receive || state===drain
  io.out.valid:=state===emit && !error
  io.out.bits.index:=feature
  val chunks=(0 until beatsPerFeature).map { i =>
    val at=(feature << log2Ceil(beatsPerFeature)) + i.U
    memory(at(indexBits-1,0))
  }
  io.out.bits.data:=Cat(chunks.reverse)
  io.busy:=state=/=idle
  io.done:=done && !error
  io.error:=error
  done:=false.B
  when(io.start.fire) {
    val bytes=io.start.bits.valueDim << 6
    val lastAddress=io.start.bits.address +& (bytes-1.U)
    val bad=(io.start.bits.valueDim=/=16.U && io.start.bits.valueDim=/=64.U && io.start.bits.valueDim=/=128.U) ||
      io.start.bits.address(log2Ceil(beatBytes)-1,0)=/=0.U || lastAddress(addrBits)
    when(bad) {error:=true.B;state:=fault}.otherwise {
      address:=io.start.bits.address
      remaining:=io.start.bits.valueDim << log2Ceil(beatsPerFeature)
      dim:=io.start.bits.valueDim;feature:=0.U;received:=0.U;state:=issue
    }
  }
  when(io.ar.fire) {
    responseLeft:=burstBeats
    remaining:=remaining-burstBeats
    address:=address+(burstBeats << log2Ceil(beatBytes))
    state:=receive
  }
  when(io.r.fire && state===receive) {
    val bad=io.r.bits.resp=/=0.U || io.r.bits.last=/=(responseLeft===1.U)
    when(bad) {error:=true.B}
    when(!error && !bad) {memory.write(received,io.r.bits.data)}
    received:=received+1.U
    responseLeft:=responseLeft-1.U
    when(io.r.bits.last) {
      when(error || bad) {state:=fault}
        .elsewhen(remaining===0.U) {state:=emit}
        .otherwise {state:=issue}
    }.elsewhen(responseLeft===1.U) {
      // The expected final beat lacked RLAST: do not start another transaction.
      state:=drain
    }
  }
  when(io.r.fire && state===drain && io.r.bits.last) {state:=fault}
  when(io.out.fire) {
    when(feature+&1.U===dim) {state:=idle;done:=true.B}
      .otherwise {feature:=feature+1.U}
  }
}
