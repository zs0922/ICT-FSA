import circt.stage.ChiselStage
// Compile EasyFloat sources alongside this entry point; do not load stale arithmetic
// classes from the optional tool bootstrap JAR.
object GenerateScoreFinalize extends App {
  val origin = classOf[easyfloat.FMA].getProtectionDomain.getCodeSource.getLocation.toString
  require(!origin.endsWith(".jar"), "EasyFloat must be compiled from current sources")
  println(s"EasyFloat arithmetic class origin: $origin")
  ChiselStage.emitSystemVerilogFile(new easyfloat.FMA(8, 23, 8, 23,nStages=2),
    Array("--target-dir", args(0)))
}
