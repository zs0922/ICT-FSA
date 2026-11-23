import chisel3._
import _root_.circt.stage.ChiselStage

/** Combinational real EasyFloat operators, shared by a serial tile controller.
  * No inference-frequency or throughput claim is made for this prototype. */
class OnlineSoftmaxArithmetic(constants: Seq[(BigInt, BigInt)], pipeline: Boolean = false) extends Module {
  val io = IO(new Bundle {
    val x = Input(UInt(32.W)); val y = Input(UInt(32.W))
    val delta_input = Input(UInt(32.W)); val base2_input = Input(UInt(32.W))
    val a = Input(UInt(32.W)); val b = Input(UInt(32.W)); val c = Input(UInt(32.W))
    val delta = Output(UInt(32.W)); val base2 = Output(UInt(32.W))
    val exp_result = Output(UInt(32.W)); val fma_result = Output(UInt(32.W))
  })
  val difference = Module(new easyfloat.FMA(8,23,8,23,nStages=if(pipeline) 2 else 0))
  difference.io.a := io.x; difference.io.b := "h3f800000".U
  difference.io.c := io.y ^ "h80000000".U
  io.delta := difference.io.out
  val conversion = Module(new easyfloat.FMA(8,23,8,23,nStages=if(pipeline) 2 else 0))
  conversion.io.a := io.delta_input; conversion.io.b := "h3fb8aa3b".U; conversion.io.c := 0.U
  io.base2 := conversion.io.out
  val exponential = Module(new easyfloat.MulAddExp2(8,23,constants,pipeline=pipeline))
  exponential.io.in_exp2 := true.B
  exponential.io.in_a := io.base2_input
  exponential.io.in_b := 0.U; exponential.io.in_c := 0.U
  io.exp_result := exponential.io.out
  val accumulation = Module(new easyfloat.FMA(8,23,8,23,nStages=if(pipeline) 2 else 0))
  accumulation.io.a := io.a; accumulation.io.b := io.b; accumulation.io.c := io.c
  io.fma_result := accumulation.io.out
}
object GenerateOnlineSoftmax extends App {
  Seq(classOf[easyfloat.FMA], classOf[easyfloat.MulAddExp2]).foreach { cls =>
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
  ChiselStage.emitSystemVerilogFile(new OnlineSoftmaxArithmetic(slopes.zip(intercepts),sys.props.getOrElse("fsa.onlinePipeline", "false").toBoolean),
    Array("--target-dir",args(0)))
}
