package fsa.frontend

import chisel3._
import chisel3.util._

/** Optional standalone attention output writer; the legacy frontend is unchanged.
  * Input/output layout: [feature][16 FP32 query values], little-endian.
  * Validate and buffer the entire tile before issuing any writes. One outstanding
  * INCR burst, <=16 beats, no 4KiB crossing. AW and W advance independently.
  * Accepted requests cannot be cancelled. A B error poisons the session after
  * draining that burst; previous writes are not rolled back. The caller must
  * quarantine the entire destination until done, and discard it on error.
  * Reset requires bus-wide quiescence; missing AW/W/B handshakes can wait forever.
  */
class AttentionOutputWrite(val addrBits: Int = 64, val dataBits: Int = 256) extends Module {
  require(addrBits >= 32)
  require(dataBits == 256, "Attention output prototype uses the NM37 256-bit bus")
  val io=IO(new Bundle {
    val start=Flipped(Decoupled(new Bundle {
      val address=UInt(addrBits.W);val valueDim=UInt(8.W)
    }))
    val in=Flipped(Decoupled(new Bundle {val data=UInt(512.W);val index=UInt(7.W)}))
    val aw=Decoupled(new Bundle {
      val address=UInt(addrBits.W);val len=UInt(8.W)
      val size=UInt(3.W);val burst=UInt(2.W)
    })
    val w=Decoupled(new Bundle {
      val data=UInt(dataBits.W);val strb=UInt((dataBits/8).W);val last=Bool()
    })
    val b=Flipped(Decoupled(new Bundle {val resp=UInt(2.W)}))
    val busy=Output(Bool());val done=Output(Bool());val error=Output(Bool())
  })
  val idle :: collect :: send :: response :: fault :: Nil=Enum(5)
  val state=RegInit(idle)
  val error=RegInit(false.B);val done=RegInit(false.B)
  val dim=RegInit(0.U(8.W));val feature=RegInit(0.U(7.W))
  val memory=Mem(128,UInt(512.W))
  val address=RegInit(0.U(addrBits.W))
  val remaining=RegInit(0.U(9.W))
  val cursor=RegInit(0.U(8.W))
  val sent=RegInit(0.U(5.W));val awSent=RegInit(false.B)
  val pageBeats=(4096.U(13.W)-address(11,0)) >> 5
  val capped=Mux(remaining<16.U,remaining,16.U)
  val burstBeats=Mux(pageBeats<capped,pageBeats,capped)
  io.start.ready:=state===idle && !error
  io.in.ready:=state===collect && !error
  io.aw.valid:=state===send && !awSent
  io.aw.bits.address:=address;io.aw.bits.len:=burstBeats-1.U
  io.aw.bits.size:=5.U;io.aw.bits.burst:=1.U
  io.w.valid:=state===send && sent<burstBeats
  val vector=memory(cursor(7,1))
  io.w.bits.data:=Mux(cursor(0),vector(511,256),vector(255,0))
  io.w.bits.strb:=Fill(dataBits/8,1.U(1.W))
  io.w.bits.last:=sent+&1.U===burstBeats
  io.b.ready:=state===response
  io.busy:=state=/=idle;io.done:=done && !error;io.error:=error
  done:=false.B
  when(io.start.fire) {
    val bytes=io.start.bits.valueDim << 6
    val lastAddress=io.start.bits.address +& (bytes-1.U)
    val bad=(io.start.bits.valueDim=/=16.U && io.start.bits.valueDim=/=64.U && io.start.bits.valueDim=/=128.U) ||
      io.start.bits.address(4,0)=/=0.U || lastAddress(addrBits)
    when(bad) {error:=true.B;state:=fault}.otherwise {
      dim:=io.start.bits.valueDim;address:=io.start.bits.address
      remaining:=io.start.bits.valueDim << 1
      feature:=0.U;cursor:=0.U;sent:=0.U;awSent:=false.B;state:=collect
    }
  }
  when(io.in.fire) {
    when(io.in.bits.index=/=feature) {error:=true.B;state:=fault}.otherwise {
      memory.write(feature,io.in.bits.data)
      when(feature+&1.U===dim) {state:=send}.otherwise {feature:=feature+1.U}
    }
  }
  when(io.aw.fire) {awSent:=true.B}
  when(io.w.fire) {sent:=sent+1.U;cursor:=cursor+1.U}
  when(state===send && (awSent || io.aw.fire) &&
      (sent===burstBeats || (io.w.fire && sent+&1.U===burstBeats))) {
    state:=response
  }
  when(io.b.fire) {
    when(io.b.bits.resp=/=0.U) {error:=true.B;state:=fault}
      .elsewhen(remaining===burstBeats) {state:=idle;done:=true.B}
      .otherwise {
        remaining:=remaining-burstBeats
        address:=address+(burstBeats << 5)
        sent:=0.U;awSent:=false.B;state:=send
      }
  }
}
