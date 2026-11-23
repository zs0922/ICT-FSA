import circt.stage.ChiselStage
object GenerateAttentionOutputWrite extends App {
  val cls=classOf[fsa.frontend.AttentionOutputWrite]
  val origin=cls.getProtectionDomain.getCodeSource.getLocation.toString
  require(!origin.endsWith(".jar"),"AttentionOutputWrite must come from current sources")
  println(s"Current source class: ${cls.getName}: $origin")
  val bits=sys.props.getOrElse("fsa.outputWriteDataBits","256").toInt
  println(s"Attention output write: addrBits=64 dataBits=$bits")
  ChiselStage.emitSystemVerilogFile(new fsa.frontend.AttentionOutputWrite(64,bits),Array("--target-dir",args(0)))
}
