package fsa.frontend

import chisel3._
import chisel3.util._

/** Optional Q/K tile transport; not instantiated by the legacy frontend.
  * Host layout is [feature slice][16 reversed-query Q rows, 16 normal-key K
  * rows], each row containing 16 little-endian FP16 values. The reader does
  * no transpose or floating-point conversion and emits scratchpad rows 0..N-1.
  * A complete tile is buffered and checked before the first row is exposed.
  * Only one <=16-beat INCR burst is outstanding, with no 4KiB crossing.
  * Pending AR requests cannot be cancelled. Faults drain the current burst
  * through RLAST and remain sticky until reset; absent RLAST may wait forever.
  * Reset requires bus quiescence or a coordinated fabric reset.
  */
class AttentionQKFetch(val addrBits: Int = 64) extends Module {
  require(addrBits >= 32)
  private val maxRows = 256
  val io = IO(new Bundle {
    val start = Flipped(Decoupled(new Bundle {
      val address = UInt(addrBits.W)
      val headDim = UInt(8.W)
    }))
    val ar = Decoupled(new Bundle {
      val address = UInt(addrBits.W)
      val len = UInt(8.W)
      val size = UInt(3.W)
      val burst = UInt(2.W)
    })
    val r = Flipped(Decoupled(new Bundle {
      val data = UInt(256.W)
      val resp = UInt(2.W)
      val last = Bool()
    }))
    val out = Decoupled(new Bundle {
      val address = UInt(9.W)
      val data = UInt(256.W)
    })
    val busy = Output(Bool())
    val done = Output(Bool())
    val error = Output(Bool())
  })
  val idle :: issue :: receive :: drain :: emit :: fault :: Nil = Enum(6)
  val state = RegInit(idle)
  val error = RegInit(false.B)
  val done = RegInit(false.B)
  val address = RegInit(0.U(addrBits.W))
  val remaining = RegInit(0.U(9.W))
  val responseLeft = RegInit(0.U(5.W))
  val received = RegInit(0.U(8.W))
  val totalRows = RegInit(0.U(9.W))
  val row = RegInit(0.U(9.W))
  val memory = Mem(maxRows, UInt(256.W))
  val pageBeats = (4096.U(13.W) - address(11, 0)) >> 5
  val capped = Mux(remaining < 16.U, remaining, 16.U)
  val burstBeats = Mux(pageBeats < capped, pageBeats, capped)

  io.start.ready := state === idle && !error
  io.ar.valid := state === issue
  io.ar.bits.address := address
  io.ar.bits.len := burstBeats - 1.U
  io.ar.bits.size := 5.U
  io.ar.bits.burst := 1.U
  io.r.ready := state === receive || state === drain
  io.out.valid := state === emit && !error
  io.out.bits.address := row
  io.out.bits.data := memory(row(7, 0))
  io.busy := state =/= idle
  io.done := done && !error
  io.error := error
  done := false.B

  when(io.start.fire) {
    val bytes = io.start.bits.headDim << 6
    val lastAddress = io.start.bits.address +& (bytes - 1.U)
    val bad = (io.start.bits.headDim =/= 16.U &&
      io.start.bits.headDim =/= 64.U && io.start.bits.headDim =/= 128.U) ||
      io.start.bits.address(4, 0) =/= 0.U || lastAddress(addrBits)
    when(bad) {
      error := true.B
      state := fault
    }.otherwise {
      address := io.start.bits.address
      remaining := io.start.bits.headDim << 1
      totalRows := io.start.bits.headDim << 1
      row := 0.U
      received := 0.U
      state := issue
    }
  }
  when(io.ar.fire) {
    responseLeft := burstBeats
    remaining := remaining - burstBeats
    address := address + (burstBeats << 5)
    state := receive
  }
  when(io.r.fire && state === receive) {
    val bad = io.r.bits.resp =/= 0.U || io.r.bits.last =/= (responseLeft === 1.U)
    when(bad) { error := true.B }
    when(!error && !bad) { memory.write(received, io.r.bits.data) }
    received := received + 1.U
    responseLeft := responseLeft - 1.U
    when(io.r.bits.last) {
      when(error || bad) { state := fault }
        .elsewhen(remaining === 0.U) { state := emit }
        .otherwise { state := issue }
    }.elsewhen(responseLeft === 1.U) {
      state := drain
    }
  }
  when(io.r.fire && state === drain && io.r.bits.last) { state := fault }
  when(io.out.fire) {
    when(row +& 1.U === totalRows) {
      state := idle
      done := true.B
    }.otherwise {
      row := row + 1.U
    }
  }
}
