import circt.stage.ChiselStage
object GenerateAttentionValueFetch extends App {
  val cls=classOf[fsa.frontend.AttentionValueFetch]
  val origin=cls.getProtectionDomain.getCodeSource.getLocation.toString
  require(!origin.endsWith(".jar"),"AttentionValueFetch must come from current sources")
  println(s"Current source class: ${cls.getName}: $origin")
  val bits=sys.props.getOrElse("fsa.valueFetchDataBits","64").toInt
  println(s"Attention V fetch: addrBits=64 dataBits=$bits")
  ChiselStage.emitSystemVerilogFile(new fsa.frontend.AttentionValueFetch(64,bits),Array("--target-dir",args(0)))
}
