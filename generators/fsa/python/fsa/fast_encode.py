"""Checked word encoder for the existing instruction ABI (no RTL changes).

Pack directly into 32-bit words, avoiding transient InstructionField objects and
128-bit instruction assembly/splitting. Unknown or derived classes retain their
legacy encoder so an overridden bits property cannot silently be bypassed.
"""
from .instructions import (
    FenceInstruction, MatrixInstruction, DMAInstruction,
    MatrixInstructionHeader, MatrixInstructionSpad, MatrixInstrucionAcc,
    DMAInstructionHeader, DMAInstrucionSRAM, DMAInstrucionMem,
)

# name, shift, inclusive minimum, exclusive maximum, bit mask
_MX_HEADER = (("semId",24,0,32,31),("acquireValid",23,0,2,1),
              ("acquireSemValue",20,0,8,7),("releaseValid",19,0,2,1),
              ("releaseSemValue",16,0,8,7),("func",11,0,32,31),
              ("waitPrevAcc",10,0,2,1))
_DMA_HEADER = _MX_HEADER[:5] + (("func",12,0,16,15),("repeat",3,0,512,511))
_ADDRESS = (("addr",12,0,1<<20,(1<<20)-1),("stride",7,-16,16,31))
_SPAD = _ADDRESS + (("revInput",6,0,2,1),("revOutput",5,0,2,1),("delayOutput",4,0,2,1))
_ACC = _ADDRESS + (("zero",6,0,2,1),)
_SRAM = _ADDRESS + (("isAccum",6,0,2,1),("mem_stride_1",0,0,64,63))
_MEM = (("addr",25,0,1<<39,(1<<39)-1),("stride_2",10,0,1<<15,(1<<15)-1),
        ("size",0,0,1024,1023))
_FENCE = (("mx",28,0,2,1),("dma",27,0,2,1),("stop",26,0,2,1))


def _pack(obj, fields):
    bits = 0
    for name, shift, lower, upper, mask in fields:
        value = getattr(obj, name)
        # Explicit checks remain enabled under python -O, unlike legacy asserts.
        if lower < 0 and isinstance(value, bool):
            raise AssertionError("Boolean fields cannot be signed")
        if not lower <= value < upper:
            raise AssertionError(f"{name}={value} outside [{lower}, {upper})")
        bits |= (value & mask) << shift
    return bits


def encode_instructions(instructions) -> tuple[int, ...]:
    """Return immutable little-word-order stream, identical to to_ui32_list()."""
    words = []
    for inst in instructions:
        kind = type(inst)
        if kind is FenceInstruction:
            words.append(_pack(inst, _FENCE))
        elif (kind is MatrixInstruction and type(inst.header) is MatrixInstructionHeader
              and type(inst.spad) is MatrixInstructionSpad and type(inst.acc) is MatrixInstrucionAcc):
            words.extend((0x20000000 | _pack(inst.header, _MX_HEADER),
                          _pack(inst.spad, _SPAD), _pack(inst.acc, _ACC)))
        elif (kind is DMAInstruction and type(inst.header) is DMAInstructionHeader
              and type(inst.sram) is DMAInstrucionSRAM and type(inst.mem) is DMAInstrucionMem):
            mem = _pack(inst.mem, _MEM)
            words.extend((0x40000000 | _pack(inst.header, _DMA_HEADER),
                          _pack(inst.sram, _SRAM), mem & 0xffffffff, mem >> 32))
        else:
            words.extend(inst.to_ui32_list())
    return tuple(words)
