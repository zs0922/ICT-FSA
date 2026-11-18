package fsa.frontend
import _root_.circt.stage.ChiselStage
object EmitFetch extends App {
  ChiselStage.emitSystemVerilogFile(new InstructionFetch(32, 256), args,
    firtoolOpts = Array("-disable-all-randomization", "-strip-debug-info"))
}
