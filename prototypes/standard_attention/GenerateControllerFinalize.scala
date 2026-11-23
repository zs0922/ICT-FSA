import chisel3._
import _root_.circt.stage.ChiselStage

/** Stable external name for the finalizer's FP32 multiplier. Its real EasyFloat
  * dependency is emitted in the SAME elaboration as the FP16 mesh and FP32
  * accumulation arithmetic, so FIRRTL resolves all arithmetic module names.
  */
class ScoreScaleFMA extends Module {
  val io = IO(new Bundle {
    val a = Input(UInt(32.W))
    val b = Input(UInt(32.W))
    val c = Input(UInt(32.W))
    val out = Output(UInt(32.W))
  })
  val arithmetic = Module(new easyfloat.FMA(8, 23, 8, 23,nStages=2))
  arithmetic.io <> io
}

/** Elaboration container only. The SV protocol wrapper instantiates its two
  * generated children directly. Public outputs keep every child interface live.
  */
class ControllerFinalizeParts extends Module {
  val controller = Module(new ControllerScoreParts)
  val scale = Module(new ScoreScaleFMA)
  val controllerIO = IO(chiselTypeOf(controller.io))
  val scaleIO = IO(chiselTypeOf(scale.io))
  controller.io <> controllerIO
  scale.io <> scaleIO
}

object GenerateControllerFinalize extends App {
  require(args.length == 1, "usage: GenerateControllerFinalize <rtl-output-dir>")
  Seq(classOf[easyfloat.FMA], classOf[fsa.arithmetic.FPArithmeticImpl],
    classOf[fsa.sa.PE[_, _]], classOf[fsa.sa.CMP[_, _]],
    classOf[fsa.sa.SystolicArray[_, _]], classOf[fsa.BankedSRAM],
    classOf[fsa.InputDelayer[_]], classOf[fsa.MatrixEngineController[_, _]],
    classOf[fsa.MatrixControlFSM], classOf[fsa.ControlGen],
    classOf[fsa.LoadStationary], classOf[ControllerScoreParts]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  ChiselStage.emitSystemVerilogFile(new ControllerFinalizeParts,
    Array("--target-dir", args(0)))
}
