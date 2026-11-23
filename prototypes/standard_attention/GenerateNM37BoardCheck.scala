// Compile current integration classes ahead of the bootstrap dependency JAR.
// This entry is elaboration only, not synthesis, timing or hardware acceptance.
object GenerateNM37BoardCheck extends App {
  Seq("fsa.AXI4FSA", "fsa.AXI4StandardAttention", "fsa.StandardAttentionBlackBox",
      "chipyard.fpga.nm37.NM37FPGATestHarness", "chipyard.fpga.nm37.EmptyNM37Config",
      "fsa.sa.SystolicArray", "easyfloat.FMA").foreach { name =>
    val origin=Class.forName(name).getProtectionDomain.getCodeSource.getLocation.toString
    require(!origin.endsWith(".jar"), s"$name must be compiled from current sources")
    println(s"Current source class: $name: $origin")
  }
  chipyard.Generator.main(args)
}
