"""Immutable attention programs; never retain caller tensor values."""
from dataclasses import dataclass
from types import SimpleNamespace
from .tensor import MTile

COMPILER_VERSION = "a150-attention-plan-v1"

@dataclass(frozen=True)
class TensorLayout:
    shape: tuple
    dtype: object
    address: int
    stride: tuple

    @classmethod
    def of(cls, tensor):
        return cls(tuple(tensor.shape), tensor.dtype, tensor.data_ptr, tuple(tensor.stride))

    def bind(self, data=None):
        tensor = MTile(self.shape, self.dtype, self.address, list(self.stride))
        tensor.data = data
        return tensor

@dataclass(frozen=True)
class CompiledAttentionPlan:
    key: tuple
    owner: str
    words: tuple
    inputs: tuple
    output: TensorLayout
    build_s: float
    encode_s: float
    packed_words: bytes = b""

    def bind(self, q, k, v):
        # Fourth allocation is the output. No data from plan compilation survives.
        tensors = [layout.bind() for layout in self.inputs]
        for tensor, array in zip(tensors[:3], (q, k, v.T)):
            tensor.data = array.tobytes(order="C")
        return SimpleNamespace(input=tensors, output=self.output.bind(),
                               instructions=(), encoded_words=self.words, encoded_bytes=self.packed_words)
