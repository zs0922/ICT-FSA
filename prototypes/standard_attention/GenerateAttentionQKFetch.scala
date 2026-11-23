import circt.stage.ChiselStage

object GenerateAttentionQKFetch extends App {
  val cls = classOf[fsa.frontend.AttentionQKFetch]
  val origin = cls.getProtectionDomain.getCodeSource.getLocation.toString
  require(!origin.endsWith(".jar"), "AttentionQKFetch must come from current sources")
  println(s"Current source class: ${cls.getName}: $origin")
  println("Attention Q/K fetch: addrBits=64 dataBits=256")
  ChiselStage.emitSystemVerilogFile(new fsa.frontend.AttentionQKFetch(64),
    Array("--target-dir", args(0)))
}
