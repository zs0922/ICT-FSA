import chisel3._
import _root_.circt.stage.ChiselStage

/** One elaboration uniquifies FP16 mesh and FP32 online/PV/normalize arithmetic.
  * Export every child IO to preserve modules instantiated directly by SV. */
class ControllerAttentionParts(constants: Seq[(BigInt, BigInt)]) extends Module {
  val controller = Module(new ControllerScoreParts)
  val scale = Module(new ScoreScaleFMA)
  val online = Module(new OnlineSoftmaxArithmetic(constants,pipeline=true))
  val pv = Module(new PVArithmetic)
  val normalize = Module(new NormalizeArithmetic("true",reciprocalFmaStages=2,productFmaStages=2))
  val controllerIO = IO(chiselTypeOf(controller.io))
  val scaleIO = IO(chiselTypeOf(scale.io))
  val onlineIO = IO(chiselTypeOf(online.io))
  val pvIO = IO(chiselTypeOf(pv.io))
  val pvUnderflow = IO(Output(Bool()))
  val normalizeIO = IO(chiselTypeOf(normalize.io))
  controller.io <> controllerIO
  scale.io <> scaleIO
  online.io <> onlineIO
  pv.io <> pvIO
  pvUnderflow := pv.underflow
  normalize.io <> normalizeIO
}
object GenerateControllerAttention extends App {
  require(args.length == 1, "usage: GenerateControllerAttention <rtl-output-dir>")
  Seq(classOf[easyfloat.FMA], classOf[easyfloat.MulAddExp2],classOf[easyfloat.Reciprocal],
    classOf[fsa.arithmetic.FPArithmeticImpl], classOf[fsa.sa.PE[_, _]],
    classOf[fsa.sa.CMP[_, _]], classOf[fsa.sa.SystolicArray[_, _]],
    classOf[fsa.BankedSRAM], classOf[fsa.InputDelayer[_]],
    classOf[fsa.MatrixEngineController[_, _]], classOf[fsa.MatrixControlFSM],
    classOf[fsa.ControlGen], classOf[fsa.LoadStationary],
    classOf[ControllerScoreParts], classOf[ScoreScaleFMA],
    classOf[OnlineSoftmaxArithmetic],classOf[PVArithmetic],classOf[NormalizeArithmetic]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  val pieces = sys.props.getOrElse("fsa.onlineExpPieces", "64").toInt
  require(pieces == 8 || pieces == 64)
  println(s"Online EXP2 pieces: $pieces; normalization reciprocal seed: true (.75)")
  val slopes=easyfloat.PyFPConst.slopes(8,23,projectDir="generators/easyfloat",pieces=pieces)
  val intercepts=easyfloat.PyFPConst.intercepts(8,23,projectDir="generators/easyfloat",pieces=pieces)
  require(slopes.size==pieces && intercepts.size==pieces)
  println("EXP2 slopes: " + slopes.map(_.toString(16)).mkString(","))
  println("EXP2 intercepts: " + intercepts.map(_.toString(16)).mkString(","))
  ChiselStage.emitSystemVerilogFile(new ControllerAttentionParts(slopes.zip(intercepts)),
    Array("--target-dir",args(0)))
}
