package fsa.dma
import chisel3._
import chisel3.util._
import chisel3.experimental.UnlocatableSourceInfo
import freechips.rocketchip.amba.axi4._
import freechips.rocketchip.diplomacy.{AddressSet, TransferSizes}
import org.chipsalliance.cde.config.Parameters
import _root_.circt.stage.ChiselStage
class StoreTest extends Module {
  val edge = AXI4EdgeParameters(
    AXI4MasterPortParameters(Seq(AXI4MasterParameters("test"))),
    AXI4SlavePortParameters(Seq(AXI4SlaveParameters(Seq(AddressSet(0, 0xffff)),
      supportsWrite=TransferSizes(1, 64))), 32), Parameters.empty, UnlocatableSourceInfo)
  val q = Module(new StoreQueue(edge, new DMARequest(8, 16), 2, new fsa.SRAMNarrowRead(8,32,16,32)))
  val req = IO(Flipped(Decoupled(UInt(9.W))))
  val awReady = IO(Input(Bool())); val wReady = IO(Input(Bool()))
  val bValid = IO(Input(Bool())); val releaseReady = IO(Input(Bool()))
  val awFire = IO(Output(Bool())); val wFire = IO(Output(Bool())); val wLast = IO(Output(Bool()))
  val readFire = IO(Output(Bool())); val releaseValid = IO(Output(Bool())); val busy = IO(Output(Bool()))
  q.io.req.valid := req.valid; req.ready := q.io.req.ready
  q.io.req.bits := 0.U.asTypeOf(q.io.req.bits)
  q.io.req.bits.repeat := req.bits
  q.io.req.bits.size := 64.U; q.io.req.bits.memStride := 64.S; q.io.req.bits.sramStride := 1.S
  q.io.semAcquire.ready := true.B; q.io.semRelease.ready := releaseReady
  q.aw.ready := awReady; q.w.ready := wReady
  q.b.valid := bValid; q.b.bits := 0.U.asTypeOf(q.b.bits)
  q.accRead.ready := true.B; q.accRead.data := 0.U.asTypeOf(q.accRead.data)
  awFire := q.aw.fire; wFire := q.w.fire; wLast := q.w.bits.last
  readFire := q.accRead.fire; releaseValid := q.io.semRelease.valid; busy := q.io.busy
}
object EmitStore extends App {
  ChiselStage.emitSystemVerilogFile(new StoreTest, args,
    firtoolOpts=Array("-disable-all-randomization", "-strip-debug-info"))
}
