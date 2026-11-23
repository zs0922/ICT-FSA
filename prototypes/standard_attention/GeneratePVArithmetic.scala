import chisel3._
import circt.stage.ChiselStage

// Same current-source EasyFloat FMA; expose its otherwise invisible FTZ event.
// Exact cancellation has raw isZero=true and is not an underflow fault.
class PVArithmetic extends easyfloat.FMA(8, 23, 8, 23, nStages = 2) {
  val underflow = IO(Output(Bool()))
  underflow := !rawFMA.io.out.isZero && io.out(30, 0) === 0.U
}
object GeneratePVArithmetic extends App {
  val origin = classOf[easyfloat.FMA].getProtectionDomain.getCodeSource.getLocation.toString
  require(!origin.endsWith(".jar"), "EasyFloat must be compiled from current sources")
  println(s"EasyFloat arithmetic class origin: $origin")
  ChiselStage.emitSystemVerilogFile(new PVArithmetic, Array("--target-dir", args(0)))
}
