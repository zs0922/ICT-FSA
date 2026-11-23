import chisel3._
import _root_.circt.stage.ChiselStage
import fsa.arithmetic._
import fsa.sa._

/** One elaboration assigns distinct names to mesh FP16 FMA and FP32 adders.
  * Current-source production mesh plus current-source EasyFloat FP32 arithmetic.
  */
class MeshCaptureParts extends Module {
  val io = IO(new Bundle {
    val pe_ctrl = Input(Vec(16, UInt(9.W)))
    val pe_valid = Input(UInt(16.W))
    val pe_data = Input(Vec(16, UInt(16.W)))
    val aligned_valid = Output(UInt(16.W))
    val aligned_bits = Output(Vec(16, UInt(32.W)))
    val raw_valid = Output(UInt(16.W))
    val raw_bits = Output(Vec(16, UInt(32.W)))
    val add_a = Input(Vec(16, UInt(32.W)))
    val add_b = Input(Vec(16, UInt(32.W)))
    val add_result = Output(Vec(16, UInt(32.W)))
  })
  val mesh = Module(new MeshProbe(16))
  mesh.io.pe_ctrl := io.pe_ctrl
  mesh.io.pe_valid := io.pe_valid
  mesh.io.pe_data := io.pe_data
  io.aligned_valid := mesh.io.aligned_valid
  io.aligned_bits := mesh.io.aligned_bits
  io.raw_valid := mesh.io.score_valid
  io.raw_bits := mesh.io.score_bits
  for (lane <- 0 until 16) {
    val adder = Module(new easyfloat.FMA(8, 23, 8, 23))
    adder.io.a := io.add_a(lane)
    adder.io.b := "h3f800000".U
    adder.io.c := io.add_b(lane)
    io.add_result(lane) := adder.io.out
  }
}
object GenerateMeshCaptureParts extends App {
  require(args.length == 1, "usage: GenerateMeshCaptureParts <rtl-output-dir>")
  Seq(classOf[easyfloat.FMA], classOf[FPArithmeticImpl], classOf[PE[_, _]],
    classOf[CMP[_, _]], classOf[SystolicArray[_, _]]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  ChiselStage.emitSystemVerilogFile(new MeshCaptureParts, Array("--target-dir", args(0)))
}
