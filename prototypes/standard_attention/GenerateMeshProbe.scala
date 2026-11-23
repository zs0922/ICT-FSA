import chisel3._
import chisel3.util._
import _root_.circt.stage.ChiselStage
import fsa.arithmetic._
import fsa.sa._

/** Direct-drive real mesh harness. No controller, SRAM or InputDelayer is modeled.
  * Control UInt uses PECtrl.asUInt: mac=bit8, acc_ui=7, load_reg_li=6,
  * load_reg_ui=5, flow_lr=4, flow_ud=3, flow_du=2, update_reg=1, exp2=0.
  * Driver must reset and flush invalid tokens before interpreting unreset links.
  */
class MeshProbe(size: Int) extends Module {
  require(size == 4 || size == 16)
  implicit val arithmetic: ArithmeticImpl[FloatPoint, FloatPoint] =
    new FPArithmeticImpl(5, 10, 8, 23, pePipeline = true)
  val io = IO(new Bundle {
    val pe_ctrl = Input(Vec(size, UInt(9.W)))
    val pe_valid = Input(UInt(size.W))
    val pe_data = Input(Vec(size, UInt(16.W)))
    val score_valid = Output(UInt(size.W))
    val score_bits = Output(Vec(size, UInt(32.W)))
    val aligned_valid = Output(UInt(size.W))
    val aligned_bits = Output(Vec(size, UInt(32.W)))
    val cycle = Output(UInt(32.W))
  })
  val mesh = Module(new SystolicArray[FloatPoint, FloatPoint](size, size, scoreProbe = true))
  mesh.io.cmp_ctrl.valid := false.B
  mesh.io.cmp_ctrl.bits := 0.U.asTypeOf(new CmpControl)
  for (r <- 0 until size) {
    mesh.io.pe_ctrl(r).valid := io.pe_valid(r)
    mesh.io.pe_ctrl(r).bits := io.pe_ctrl(r).asTypeOf(new PECtrl)
    mesh.io.pe_data(r) := io.pe_data(r).asTypeOf(arithmetic.elemType)
  }
  val raw = mesh.io.score_probe.get
  io.score_valid := VecInit(raw.map(_.valid)).asUInt
  val alignedValid = Wire(Vec(size, Bool()))
  for (c <- 0 until size) {
    io.score_bits(c) := raw(c).bits.asUInt
    val delay = size - 1 - c
    io.aligned_bits(c) := ShiftRegister(raw(c).bits.asUInt, delay)
    alignedValid(c) := ShiftRegister(raw(c).valid, delay, false.B, true.B)
  }
  io.aligned_valid := alignedValid.asUInt
  val cycle = RegInit(0.U(32.W))
  cycle := cycle + 1.U
  io.cycle := cycle
}

object GenerateMeshProbe extends App {
  require(args.length == 2, "usage: GenerateMeshProbe <rtl-output-dir> <4|16>")
  // A dependency JAR may bootstrap tools, but no stale mesh or arithmetic classes.
  Seq(classOf[easyfloat.FMA], classOf[FPArithmeticImpl], classOf[PE[_, _]],
    classOf[CMP[_, _]], classOf[SystolicArray[_, _]]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  ChiselStage.emitSystemVerilogFile(new MeshProbe(args(1).toInt),
    Array("--target-dir", args(0)))
}

/** Compatibility smoke: intentionally omit scoreProbe, preserving legacy ports.
  * This checks default elaboration/ports only, not full legacy functional regression.
  */
object GenerateDefaultMesh extends App {
  require(args.length == 2, "usage: GenerateDefaultMesh <rtl-output-dir> <4|16>")
  val size = args(1).toInt
  require(size == 4 || size == 16)
  implicit val arithmetic: ArithmeticImpl[FloatPoint, FloatPoint] =
    new FPArithmeticImpl(5, 10, 8, 23, pePipeline = true)
  ChiselStage.emitSystemVerilogFile(new SystolicArray[FloatPoint, FloatPoint](size, size),
    Array("--target-dir", args(0)))
}
