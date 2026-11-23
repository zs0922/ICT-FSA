package fsa

import chisel3._
import org.chipsalliance.cde.config.{Field, Parameters}
import org.chipsalliance.diplomacy.lazymodule._
import freechips.rocketchip.amba.axi4._
import freechips.rocketchip.diplomacy.{AddressSet, IdRange, RegionType, TransferSizes}
import freechips.rocketchip.resources.SimpleDevice
import freechips.rocketchip.util.ElaborationArtefacts

/** Compile-time replacement, never runtime muxing or a second legacy PE array. */
case object StandardAttentionModeKey extends Field[Boolean](false)

class AXI4StandardAttention(implicit p: Parameters) extends LazyModule {
  private val device = new SimpleDevice("standard-attention", Seq("ict,standard-attention-v1"))
  val configNode = AXI4SlaveNode(Seq(AXI4SlavePortParameters(
    slaves = Seq(AXI4SlaveParameters(
      // Keep the XDMA Lite master at its full 32-bit address width. A narrow
      // 0x9000 page here would negotiate only 16 bits and alias high addresses
      // before the full-width bridge can reject them. The bridge itself accepts
      // only the 0x9000/256B page; all other control addresses return SLVERR.
      address = Seq(AddressSet(BigInt(0), BigInt("ffffffff", 16))),
      resources = device.reg("control"), regionType = RegionType.UNCACHED,
      executable = false, supportsRead = TransferSizes(4, 4), supportsWrite = TransferSizes(4, 4))),
    beatBytes = 4)))
  // Four allocated IDs retain the router's two-bit fault-detection boundary.
  // Only read IDs 0/1 and write ID0 are issued; xbar remaps this master's range.
  val memNode = AXI4MasterNode(Seq(AXI4MasterPortParameters(
    masters = Seq(AXI4MasterParameters(name = "standard-attention", id = IdRange(0, 4))))))

  lazy val module = new LazyModuleImp(this) {
    require(configNode.in.size == 1 && memNode.out.size == 1, "Standard attention requires one control and one memory port")
    val (control, controlEdge) = configNode.in.head
    val (memory, memoryEdge) = memNode.out.head
    val cp = controlEdge.bundle
    val mp = memoryEdge.bundle
    require(cp.dataBits == 32 && cp.addrBits == 32 && cp.idBits >= 1 && cp.idBits <= 4,
      s"Unsupported standard control bundle: $cp; never truncate incoming addresses or IDs")
    require(mp.dataBits == 256 && mp.addrBits >= 28 && mp.addrBits <= 64,
      s"Standard attention needs AXI256 and address width 28..64: $mp")
    require(mp.idBits == 2, s"Standard attention requires exactly two local ID bits, got ${mp.idBits}; no response-ID truncation")
    val core = Module(new StandardAttentionBlackBox)
    core.io.clk := clock
    core.io.reset := reset.asBool

    core.io.s_aw_valid := control.aw.valid
    control.aw.ready := core.io.s_aw_ready
    core.io.s_aw_address := control.aw.bits.addr
    core.io.s_aw_id := control.aw.bits.id
    core.io.s_aw_len := control.aw.bits.len
    core.io.s_aw_size := control.aw.bits.size
    core.io.s_aw_burst := control.aw.bits.burst
    core.io.s_aw_lock := control.aw.bits.lock
    core.io.s_w_valid := control.w.valid
    control.w.ready := core.io.s_w_ready
    core.io.s_w_data := control.w.bits.data
    core.io.s_w_strb := control.w.bits.strb
    core.io.s_w_last := control.w.bits.last
    control.b.valid := core.io.s_b_valid
    core.io.s_b_ready := control.b.ready
    control.b.bits := 0.U.asTypeOf(control.b.bits)
    control.b.bits.resp := core.io.s_b_resp
    control.b.bits.id := core.io.s_b_id(cp.idBits - 1, 0)
    core.io.s_ar_valid := control.ar.valid
    control.ar.ready := core.io.s_ar_ready
    core.io.s_ar_address := control.ar.bits.addr
    core.io.s_ar_id := control.ar.bits.id
    core.io.s_ar_len := control.ar.bits.len
    core.io.s_ar_size := control.ar.bits.size
    core.io.s_ar_burst := control.ar.bits.burst
    core.io.s_ar_lock := control.ar.bits.lock
    control.r.valid := core.io.s_r_valid
    core.io.s_r_ready := control.r.ready
    control.r.bits := 0.U.asTypeOf(control.r.bits)
    control.r.bits.data := core.io.s_r_data
    control.r.bits.resp := core.io.s_r_resp
    control.r.bits.last := core.io.s_r_last
    control.r.bits.id := core.io.s_r_id(cp.idBits - 1, 0)
    if(cp.idBits < 4) {
      when(core.io.s_b_valid) { assert(core.io.s_b_id(3, cp.idBits) === 0.U) }
      when(core.io.s_r_valid) { assert(core.io.s_r_id(3, cp.idBits) === 0.U) }
    }

    memory.aw.valid := core.io.aw_valid
    core.io.aw_ready := memory.aw.ready
    memory.aw.bits := 0.U.asTypeOf(memory.aw.bits)
    memory.aw.bits.addr := core.io.aw_address(mp.addrBits - 1, 0)
    memory.aw.bits.id := core.io.aw_id
    memory.aw.bits.len := core.io.aw_len
    memory.aw.bits.size := core.io.aw_size
    memory.aw.bits.burst := core.io.aw_burst
    memory.w.valid := core.io.w_valid
    core.io.w_ready := memory.w.ready
    memory.w.bits := 0.U.asTypeOf(memory.w.bits)
    memory.w.bits.data := core.io.w_data
    memory.w.bits.strb := core.io.w_strb
    memory.w.bits.last := core.io.w_last
    core.io.b_valid := memory.b.valid
    memory.b.ready := core.io.b_ready
    core.io.b_resp := memory.b.bits.resp
    core.io.b_id := memory.b.bits.id
    memory.ar.valid := core.io.ar_valid
    core.io.ar_ready := memory.ar.ready
    memory.ar.bits := 0.U.asTypeOf(memory.ar.bits)
    memory.ar.bits.addr := core.io.ar_address(mp.addrBits - 1, 0)
    memory.ar.bits.id := core.io.ar_id
    memory.ar.bits.len := core.io.ar_len
    memory.ar.bits.size := core.io.ar_size
    memory.ar.bits.burst := core.io.ar_burst
    core.io.r_valid := memory.r.valid
    memory.r.ready := core.io.r_ready
    core.io.r_data := memory.r.bits.data
    core.io.r_resp := memory.r.bits.resp
    core.io.r_last := memory.r.bits.last
    core.io.r_id := memory.r.bits.id
    // Fixed physical guard inside the packaged core rejects entire descriptors
    // before side effects. These assertions additionally check adapter wiring.
    when(core.io.aw_valid) { assert(core.io.aw_address < "h10000000".U) }
    when(core.io.ar_valid) { assert(core.io.ar_address < "h10000000".U) }
    if(mp.addrBits < 64) {
      when(core.io.aw_valid) { assert(core.io.aw_address(63, mp.addrBits) === 0.U) }
      when(core.io.ar_valid) { assert(core.io.ar_address(63, mp.addrBits) === 0.U) }
    }
    ElaborationArtefacts.add("StandardAttentionConfig.json", s"""{
      "interface": "SA01", "version": 1, "control_base": 36864,
      "physical_base": 0, "physical_limit": 268435456,
      "sa_rows": 16, "sa_cols": 16, "head_dimensions": [16,64,128],
      "memory_data_bits": ${mp.dataBits}, "memory_address_bits": ${mp.addrBits},
      "local_memory_id_bits": ${mp.idBits}, "control_id_bits": ${cp.idBits},
      "startup_flush_cycles": 96, "legacy_instruction_interface": false
    }""")
  }
}
