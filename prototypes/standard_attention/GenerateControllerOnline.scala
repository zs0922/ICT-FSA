import chisel3._
import _root_.circt.stage.ChiselStage

/** One elaboration owns all arithmetic names, including the FP16 mesh and the
  * FP32 score/online operators. SV instantiates the emitted children directly. */
class ControllerOnlineParts(constants: Seq[(BigInt, BigInt)]) extends Module {
  val controller = Module(new ControllerScoreParts)
  val scale = Module(new ScoreScaleFMA)
  val online = Module(new OnlineSoftmaxArithmetic(constants,pipeline=true))
  val controllerIO = IO(chiselTypeOf(controller.io))
  val scaleIO = IO(chiselTypeOf(scale.io))
  val onlineIO = IO(chiselTypeOf(online.io))
  controller.io <> controllerIO
  scale.io <> scaleIO
  online.io <> onlineIO
}

object GenerateControllerOnline extends App {
  require(args.length == 1, "usage: GenerateControllerOnline <rtl-output-dir>")
  Seq(classOf[easyfloat.FMA], classOf[easyfloat.MulAddExp2],
    classOf[fsa.arithmetic.FPArithmeticImpl], classOf[fsa.sa.PE[_, _]],
    classOf[fsa.sa.CMP[_, _]], classOf[fsa.sa.SystolicArray[_, _]],
    classOf[fsa.BankedSRAM], classOf[fsa.InputDelayer[_]],
    classOf[fsa.MatrixEngineController[_, _]], classOf[fsa.MatrixControlFSM],
    classOf[fsa.ControlGen], classOf[fsa.LoadStationary],
    classOf[ControllerScoreParts], classOf[ScoreScaleFMA],
    classOf[OnlineSoftmaxArithmetic]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  val pieces = sys.props.getOrElse("fsa.onlineExpPieces", "64").toInt
  require(pieces == 8 || pieces == 64, "online EXP2 comparison supports only 8 or 64 pieces")
  println(s"Online EXP2 pieces: $pieces")
  val slopes = easyfloat.PyFPConst.slopes(8,23,projectDir="generators/easyfloat",pieces=pieces)
  val intercepts = easyfloat.PyFPConst.intercepts(8,23,projectDir="generators/easyfloat",pieces=pieces)
  require(slopes.size == pieces && intercepts.size == pieces)
  println("EXP2 slopes: " + slopes.map(_.toString(16)).mkString(","))
  println("EXP2 intercepts: " + intercepts.map(_.toString(16)).mkString(","))
  ChiselStage.emitSystemVerilogFile(new ControllerOnlineParts(slopes.zip(intercepts)),
    Array("--target-dir", args(0)))
}
