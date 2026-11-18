package fsa.frontend

import chisel3._
import chisel3.util._

/** Single outstanding AXI burst, with a reserved full-burst receive FIFO.
  * Request/data/control use the DUT clock. Errors poison the session until reset.
  */
class InstructionFetch(val addrBits: Int, val dataBits: Int, val burstBeats: Int = 16,
                       val fifoBeats: Int = 32) extends Module {
  require(dataBits >= 32 && isPow2(dataBits / 8) && dataBits <= 512)
  require(isPow2(burstBeats) && burstBeats <= 16 && fifoBeats >= 2 * burstBeats)
  val beatBytes = dataBits / 8
  val wordsPerBeat = dataBits / 32
  val io = IO(new Bundle {
    val start = Flipped(Decoupled(new Bundle {
      val address = UInt(addrBits.W)
      val words = UInt(32.W)
    }))
    val ar = Decoupled(new Bundle { val address = UInt(addrBits.W); val len = UInt(8.W) })
    val r = Flipped(Decoupled(new Bundle {
      val data = UInt(dataBits.W); val resp = UInt(2.W); val last = Bool()
    }))
    val out = Decoupled(UInt(32.W))
    val busy = Output(Bool()); val done = Output(Bool()); val error = Output(Bool())
    val emitted = Output(UInt(32.W))
    val emptyCycles = Output(UInt(32.W))
  })
  val running = RegInit(false.B)
  val done = RegInit(false.B)
  val error = RegInit(false.B)
  val address = Reg(UInt(addrBits.W))
  val beatsLeft = RegInit(0.U(32.W))
  val wordsLeft = RegInit(0.U(32.W))
  val outstanding = RegInit(false.B)
  val responseLeft = Reg(UInt(8.W))
  val wordIndex = RegInit(0.U(math.max(1, log2Ceil(wordsPerBeat)).W))
  val emitted = RegInit(0.U(32.W))
  val emptyCycles = RegInit(0.U(32.W))
  val fifo = Module(new Queue(UInt(dataBits.W), fifoBeats))
  val pageBeats = (4096.U(13.W) - address(11,0)) >> log2Ceil(beatBytes)
  val maxBeats = Mux(beatsLeft < burstBeats.U, beatsLeft, burstBeats.U)
  val issueBeats = Mux(pageBeats < maxBeats, pageBeats, maxBeats)

  io.start.ready := !running && !outstanding && !fifo.io.deq.valid && !error
  when(io.start.fire) {
    val roundedBytes = ((io.start.bits.words +& (wordsPerBeat - 1).U) >> log2Ceil(wordsPerBeat)) << log2Ceil(beatBytes)
    val end = io.start.bits.address +& roundedBytes
    when(io.start.bits.words === 0.U || io.start.bits.words > (1 << 20).U ||
         io.start.bits.address(log2Ceil(beatBytes)-1,0) =/= 0.U || end > ((BigInt(1) << addrBits)-1).U) {
      error := true.B
    }.otherwise {
      running := true.B; done := false.B
      address := io.start.bits.address
      beatsLeft := (io.start.bits.words +& (wordsPerBeat - 1).U) >> log2Ceil(wordsPerBeat)
      wordsLeft := io.start.bits.words
      emitted := 0.U; emptyCycles := 0.U; wordIndex := 0.U
    }
  }
  // Reserve a complete burst before AR. The payload and valid remain stable
  // under AR backpressure because only the consumer can lower FIFO occupancy.
  io.ar.valid := running && !error && !outstanding && beatsLeft =/= 0.U && fifo.io.count <= (fifoBeats-burstBeats).U
  io.ar.bits.address := address
  io.ar.bits.len := issueBeats - 1.U
  when(io.ar.fire) {
    outstanding := true.B; responseLeft := issueBeats
    beatsLeft := beatsLeft - issueBeats
    address := address + (issueBeats << log2Ceil(beatBytes))
  }
  val badResponse = io.r.bits.resp =/= 0.U || io.r.bits.last =/= (responseLeft === 1.U)
  io.r.ready := outstanding && (error || fifo.io.enq.ready)
  fifo.io.enq.valid := io.r.valid && outstanding && !error && !badResponse
  fifo.io.enq.bits := io.r.bits.data
  when(io.r.fire) {
    when(badResponse) { error := true.B }
    responseLeft := responseLeft - 1.U
    when(io.r.bits.last) { outstanding := false.B }
  }
  io.out.valid := fifo.io.deq.valid && running && !error && wordsLeft =/= 0.U
  io.out.bits := (fifo.io.deq.bits >> (wordIndex << 5))(31,0)
  val lastWordInBeat = wordIndex === (wordsPerBeat-1).U || wordsLeft === 1.U
  fifo.io.deq.ready := io.out.fire && lastWordInBeat
  when(io.out.fire) {
    emitted := emitted + 1.U; wordsLeft := wordsLeft - 1.U
    wordIndex := Mux(lastWordInBeat, 0.U, wordIndex + 1.U)
    when(wordsLeft === 1.U) { running := false.B; done := true.B }
  }
  when(running && io.out.ready && !io.out.valid && !error) { emptyCycles := emptyCycles + 1.U }
  io.busy := running || outstanding
  io.done := done && !error
  io.error := error
  io.emitted := emitted
  io.emptyCycles := emptyCycles
}
