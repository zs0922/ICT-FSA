import chisel3._
import _root_.circt.stage.ChiselStage
class NormalizeArithmetic(seed: String, reciprocalFmaStages: Int = 0, productFmaStages: Int = 0) extends Module {
  require(reciprocalFmaStages == 0 || reciprocalFmaStages == 2)
  require(productFmaStages == 0 || productFmaStages == 2)
  val io=IO(new Bundle {
    val denominator=Input(UInt(32.W)); val reciprocal_enable=Input(Bool())
    val reciprocal_valid=Output(Bool()); val reciprocal=Output(UInt(32.W))
    val numerator=Input(Vec(16,UInt(32.W))); val factors=Input(Vec(16,UInt(32.W)))
    val result=Output(Vec(16,UInt(32.W)))
  })
  val r=Module(if(seed == "default") new easyfloat.Reciprocal(8,23,fmaLatency=reciprocalFmaStages)
    else new easyfloat.Reciprocal(8,23,fmaLatency=reciprocalFmaStages,useThreeQuarterSeed=seed.toBoolean))
  val f=Module(new easyfloat.RawFloat_FMA(9,24,9,24,9,24,nStages=reciprocalFmaStages))
  r.io.in:=io.denominator; r.io.in_valid:=io.reciprocal_enable
  f.io.a:=r.io.fma_rawA; f.io.b:=r.io.fma_rawB; f.io.c:=r.io.fma_rawC
  r.io.fma_rounded_result:=easyfloat.Rounding.round(f.io.out,easyfloat.RoundingMode.RNE,8,23)
  io.reciprocal_valid:=r.io.out.valid; io.reciprocal:=r.io.out.bits
  for(i<-0 until 16) {
    val m=Module(new easyfloat.FMA(8,23,8,23,nStages=productFmaStages))
    m.io.a:=io.numerator(i);m.io.b:=io.factors(i);m.io.c:=0.U
    io.result(i):=m.io.out
  }
}
object GenerateNormalize extends App {
 Seq(classOf[easyfloat.Reciprocal],classOf[easyfloat.RawFloat_FMA],classOf[easyfloat.FMA]).foreach { c=>
 val origin=c.getProtectionDomain.getCodeSource.getLocation.toString
 require(!origin.endsWith(".jar"),s"${c.getName} must come from current sources")
 println(s"Current source class: ${c.getName}: $origin") }
 ChiselStage.emitSystemVerilogFile(new NormalizeArithmetic(sys.props.getOrElse("fsa.normalizeSeed", "true"),
   sys.props.getOrElse("fsa.normalizeFmaStages", "0").toInt,
   sys.props.getOrElse("fsa.normalizeProductStages", "0").toInt),Array("--target-dir",args(0)))
}
