import chisel3._
import _root_.circt.stage.ChiselStage
/** Single elaboration retains the production-candidate V reader, writer and compute
  * children with their distinct names. Read interface is fixed at NM37's 256b. */
class WritebackControllerAttentionParts(constants: Seq[(BigInt,BigInt)]) extends MemoryControllerAttentionParts(constants) {
  val writer=Module(new fsa.frontend.AttentionOutputWrite(64,256))
  val writerIO=IO(chiselTypeOf(writer.io))
  writer.io <> writerIO
}
object GenerateWritebackControllerAttention extends App {
  require(args.length == 1, "usage: GenerateWritebackControllerAttention <rtl-output-dir>")
  Seq(classOf[fsa.frontend.AttentionOutputWrite],classOf[fsa.frontend.AttentionValueFetch],classOf[easyfloat.FMA], classOf[easyfloat.MulAddExp2],classOf[easyfloat.Reciprocal],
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
  ChiselStage.emitSystemVerilogFile(new WritebackControllerAttentionParts(slopes.zip(intercepts)),
    Array("--target-dir",args(0)))
}
