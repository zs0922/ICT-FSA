package fsa

import chisel3._
import chisel3.experimental.IntParam
import chisel3.util.HasBlackBoxPath
import java.nio.file.{Files, Path, Paths}
import java.security.MessageDigest

/** Loaded only when standard-attention mode is explicitly instantiated. */
private[fsa] object StandardAttentionRTL {
  def checkedFiles(): Seq[Path] = {
    val configured = sys.props.getOrElse("fsa.standardAttentionRTL",
      throw new IllegalArgumentException("Standard attention requires -Dfsa.standardAttentionRTL=<verified package directory>; legacy mode does not require it"))
    val root = Paths.get(configured).toRealPath()
    require(Files.isDirectory(root), s"Not an RTL package directory: $root")
    val manifestPath = root.resolve("manifest.json")
    require(Files.isRegularFile(manifestPath), s"Missing standard-attention manifest: $manifestPath")
    val manifest = ujson.read(new String(Files.readAllBytes(manifestPath), java.nio.charset.StandardCharsets.UTF_8))
    require(manifest("schema_version").num == 1, "Unsupported standard-attention manifest schema")
    require(manifest("top").str == "axi_control_attention", "Incorrect standard-attention top")
    require(manifest("data_bits").num == 256 && manifest("control_data_bits").num == 32, "Incorrect packaged bus widths")
    require(manifest("physical_base").num == 0 && manifest("physical_limit").num == 268435456,
      "Package must use the verified fixed 256MiB physical window")
    require(manifest("control_page_base").num == 36864, "Package control page must be 0x9000")
    val names = manifest("rtl_files").arr.toSeq.map(_.str)
    require(names == Seq("standard_attention_core.sv"), "Expected one self-contained namespaced RTL bundle")
    names.map { name =>
      val relative = Paths.get(name)
      require(!relative.isAbsolute && name.nonEmpty, "Invalid RTL path")
      val file = root.resolve(relative).toRealPath()
      require(file.startsWith(root) && Files.isRegularFile(file), s"RTL path escapes package: $name")
      val bytes = Files.readAllBytes(file)
      val sha = MessageDigest.getInstance("SHA-256").digest(bytes).map(b => f"${b & 0xff}%02x").mkString
      require(sha == manifest("sha256")(name).str, s"Packaged RTL hash mismatch: $name")
      file
    }
  }
}

/** Exactly one instantiated standard core; its generated carrier is not a top. */
class StandardAttentionBlackBox extends BlackBox(Map(
  "PAGE_BASE" -> IntParam(BigInt(0x9000)),
  "PHYSICAL_BASE" -> IntParam(BigInt(0)),
  "PHYSICAL_LIMIT" -> IntParam(BigInt(0x10000000))
)) with HasBlackBoxPath {
  override def desiredName: String = "axi_control_attention"
  val io = IO(new Bundle {
    val clk = Input(Clock())
    val reset = Input(Bool())
    val initialized = Output(Bool())
    val busy = Output(Bool())
    val tile_done = Output(Bool())
    val protocol_error = Output(Bool())
    val aw_valid = Output(Bool())
    val aw_ready = Input(Bool())
    val aw_address = Output(UInt(64.W))
    val aw_len = Output(UInt(8.W))
    val aw_size = Output(UInt(3.W))
    val aw_burst = Output(UInt(2.W))
    val w_valid = Output(Bool())
    val w_ready = Input(Bool())
    val w_data = Output(UInt(256.W))
    val w_strb = Output(UInt(32.W))
    val w_last = Output(Bool())
    val b_valid = Input(Bool())
    val b_ready = Output(Bool())
    val b_resp = Input(UInt(2.W))
    val b_id = Input(UInt(2.W))
    val aw_id = Output(UInt(2.W))
    val ar_valid = Output(Bool())
    val ar_ready = Input(Bool())
    val ar_address = Output(UInt(64.W))
    val ar_len = Output(UInt(8.W))
    val ar_size = Output(UInt(3.W))
    val ar_burst = Output(UInt(2.W))
    val r_valid = Input(Bool())
    val r_ready = Output(Bool())
    val r_data = Input(UInt(256.W))
    val r_resp = Input(UInt(2.W))
    val r_last = Input(Bool())
    val done_job_id = Output(UInt(32.W))
    val ar_id = Output(UInt(2.W))
    val r_id = Input(UInt(2.W))
    val s_aw_valid = Input(Bool())
    val s_aw_ready = Output(Bool())
    val s_aw_address = Input(UInt(64.W))
    val s_w_valid = Input(Bool())
    val s_w_ready = Output(Bool())
    val s_w_data = Input(UInt(32.W))
    val s_w_strb = Input(UInt(4.W))
    val s_b_valid = Output(Bool())
    val s_b_ready = Input(Bool())
    val s_b_resp = Output(UInt(2.W))
    val s_ar_valid = Input(Bool())
    val s_ar_ready = Output(Bool())
    val s_ar_address = Input(UInt(64.W))
    val s_r_valid = Output(Bool())
    val s_r_ready = Input(Bool())
    val s_r_data = Output(UInt(32.W))
    val s_r_resp = Output(UInt(2.W))
    val s_aw_id = Input(UInt(4.W))
    val s_ar_id = Input(UInt(4.W))
    val s_aw_len = Input(UInt(8.W))
    val s_ar_len = Input(UInt(8.W))
    val s_aw_size = Input(UInt(3.W))
    val s_ar_size = Input(UInt(3.W))
    val s_aw_burst = Input(UInt(2.W))
    val s_ar_burst = Input(UInt(2.W))
    val s_aw_lock = Input(Bool())
    val s_ar_lock = Input(Bool())
    val s_w_last = Input(Bool())
    val s_b_id = Output(UInt(4.W))
    val s_r_id = Output(UInt(4.W))
    val s_r_last = Output(Bool())
  })
  StandardAttentionRTL.checkedFiles().foreach(path => addPath(path.toString))
}
