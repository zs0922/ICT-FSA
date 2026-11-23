import chisel3._
import chisel3.util._
import _root_.circt.stage.ChiselStage
import org.chipsalliance.cde.config.Parameters
import fsa._
import fsa.arithmetic._
import fsa.isa._
import fsa.sa._

/** Prototype-only function 31. No production ISA or default plan is changed.
  * Finish means the fixed schedule has issued its controls, NOT score completion.
  * The external capture wrapper must reserve space before issue and hold its own
  * busy state until capture/addition/output has drained.
  */
class PrototypeDotScore(val rows: Int, val cols: Int, ap: HasArithmeticParams)
  extends ExecutionPlan {
  require(ap.peLatency == 1 && ap.spadLatency == 2)
  readScratchPad(0, rows, None)
  mac.flow_up(ap.spadLatency, rows, 1 + ap.peLatency)
  flow_lr.flow_up(ap.spadLatency, rows, 1 + ap.peLatency)
  releaseSemaphore(rows - 1)
  setConflictFree(computeMaxCycle - 1)
}

/** Real controller + synchronous banked scratchpad + production input alignment.
  * Only host preload and instruction presentation are simplified. This is not
  * the full FSA frontend/DMA/top and does not test semaphore acquire semantics.
  * Full-row preload never overlaps controller activity in the accepted tests.
  */
class ControllerScoreParts extends Module {
  private val n = 16
  private val defaults = FSAParams(n, n, 512, 128)
  implicit val p: Parameters = Parameters.empty.alterPartial {
    case FSA => Some(defaults.copy(supportedExecutionPlans = (r, c, ap) =>
      defaults.supportedExecutionPlans(r, c, ap) :+
        (31.U -> new PrototypeDotScore(r, c, ap))))
  }
  implicit val arithmetic: ArithmeticImpl[FloatPoint, FloatPoint] =
    new FPArithmeticImpl(5, 10, 8, 23, pePipeline = true)
  val io = IO(new Bundle {
    val cmd_valid = Input(Bool())
    val cmd_ready = Output(Bool())
    val cmd_dot = Input(Bool())
    val cmd_addr = Input(UInt(9.W))
    val write_valid = Input(Bool())
    val write_ready = Output(Bool())
    val write_addr = Input(UInt(9.W))
    val write_data = Input(Vec(n, UInt(16.W)))
    val ctrl_busy = Output(Bool())
    val read_valid = Output(Bool())
    val read_addr = Output(UInt(9.W))
    val read_data = Output(Vec(n, UInt(16.W)))
    val pe_valid = Output(UInt(n.W))
    val pe_ctrl = Output(Vec(n, UInt(9.W)))
    val pe_data = Output(Vec(n, UInt(16.W)))
    val score_valid = Output(UInt(n.W))
    val score_bits = Output(Vec(n, UInt(32.W)))
    val aligned_valid = Output(UInt(n.W))
    val aligned_bits = Output(Vec(n, UInt(32.W)))
    val add_a = Input(Vec(n, UInt(32.W)))
    val add_b = Input(Vec(n, UInt(32.W)))
    val add_result = Output(Vec(n, UInt(32.W)))
    val cycle = Output(UInt(32.W))
  })

  val controller = Module(new MatrixEngineController(arithmetic))
  val sram = Module(new BankedSRAM(512, n, 16, 2, 8,
    nFullRead = 1, nFullWrite = 1, nNarrowRead = 0, nNarrowWrite = 0,
    moduleName = "ControllerScoreScratchpad"))
  val delayer = Module(new InputDelayer(n, arithmetic.elemType, 1 + arithmetic.peLatency))
  val mesh = Module(new SystolicArray[FloatPoint, FloatPoint](n, n, scoreProbe = true))

  // Serialize prototype commands; the external wrapper additionally blocks
  // commands while an unstalled wavefront or capture/addition remains pending.
  controller.io.in.valid := io.cmd_valid && !controller.io.busy
  io.cmd_ready := controller.io.in.ready && !controller.io.busy
  controller.io.in.bits := 0.U.asTypeOf(controller.io.in.bits)
  controller.io.in.bits.header.func := Mux(io.cmd_dot, 31.U, ISA.MxFunc.LOAD_STATIONARY)
  controller.io.in.bits.header.waitPrevAcc := true.B
  controller.io.in.bits.spad.addr := io.cmd_addr
  controller.io.in.bits.spad.stride := 1.S
  controller.io.in.bits.spad.revInput := io.cmd_dot
  controller.io.in.bits.spad.revOutput := io.cmd_dot
  controller.io.in.bits.spad.delayOutput := io.cmd_dot
  io.ctrl_busy := controller.io.busy

  val read = sram.io.fullRead.head
  read.valid := controller.io.sp_read.valid && !controller.io.sp_read.bits.is_constant
  read.addr := controller.io.sp_read.bits.addr
  read.setFullMask()
  val write = sram.io.fullWrite.head
  write.valid := io.write_valid && !controller.io.busy && !io.cmd_valid
  write.addr := io.write_addr
  write.data := io.write_data
  write.setFullMask()
  io.write_ready := write.ready && !controller.io.busy && !io.cmd_valid
  assert(!read.valid || read.ready)
  assert(!controller.io.sp_read.valid || !controller.io.sp_read.bits.is_constant)
  assert(!controller.io.cmp_ctrl.valid)
  assert(!controller.io.acc_read.valid)
  assert(!controller.io.acc_ctrl.map(_.valid).reduce(_ || _))
  io.read_valid := read.valid
  io.read_addr := read.addr
  io.read_data := read.data

  // Identical latency and flag wiring to production FSA.scala.
  delayer.io.in.valid := RegNext(controller.io.sp_read.valid, false.B)
  delayer.io.in.bits.data := read.data.asTypeOf(delayer.io.in.bits.data)
  delayer.io.in.bits.rev_input := RegNext(controller.io.sp_read.bits.rev_sram_out)
  delayer.io.in.bits.delay_output := RegNext(controller.io.sp_read.bits.delay_sram_out)
  delayer.io.in.bits.rev_output := RegNext(controller.io.sp_read.bits.rev_delayer_out)
  mesh.io.pe_data := ShiftRegister(delayer.io.out, arithmetic.spadLatency - 1)
  mesh.io.pe_ctrl := controller.io.pe_ctrl
  mesh.io.cmp_ctrl := controller.io.cmp_ctrl
  io.pe_valid := VecInit(controller.io.pe_ctrl.map(_.valid)).asUInt
  for (r <- 0 until n) {
    io.pe_ctrl(r) := controller.io.pe_ctrl(r).bits.asUInt
    io.pe_data(r) := mesh.io.pe_data(r).asUInt
  }

  val raw = mesh.io.score_probe.get
  io.score_valid := VecInit(raw.map(_.valid)).asUInt
  val alignedValid = Wire(Vec(n, Bool()))
  for (c <- 0 until n) {
    io.score_bits(c) := raw(c).bits.asUInt
    io.aligned_bits(c) := ShiftRegister(raw(c).bits.asUInt, n - 1 - c)
    alignedValid(c) := ShiftRegister(raw(c).valid, n - 1 - c, false.B, true.B)
    val adder = Module(new easyfloat.FMA(8, 23, 8, 23, nStages=2))
    adder.io.a := io.add_a(c)
    adder.io.b := "h3f800000".U
    adder.io.c := io.add_b(c)
    io.add_result(c) := adder.io.out
  }
  io.aligned_valid := alignedValid.asUInt
  val cycle = RegInit(0.U(32.W))
  cycle := cycle + 1.U
  io.cycle := cycle
}

object GenerateControllerScore extends App {
  require(args.length == 1, "usage: GenerateControllerScore <rtl-output-dir>")
  Seq(classOf[easyfloat.FMA], classOf[FPArithmeticImpl], classOf[PE[_, _]],
    classOf[CMP[_, _]], classOf[SystolicArray[_, _]], classOf[BankedSRAM],
    classOf[InputDelayer[_]], classOf[MatrixEngineController[_, _]],
    classOf[MatrixControlFSM], classOf[ControlGen], classOf[LoadStationary]).foreach { cls =>
    val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"${cls.getName} must be compiled from current sources")
    println(s"Current source class: ${cls.getName}: $origin")
  }
  ChiselStage.emitSystemVerilogFile(new ControllerScoreParts, Array("--target-dir", args(0)))
}
