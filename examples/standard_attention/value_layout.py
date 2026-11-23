"""Pack CPU FP32 V for the experimental AXI value reader; no FPGA calls."""
from dataclasses import dataclass
import torch


@dataclass(frozen=True)
class PackedValues:
    payload: bytes
    kv_length: int
    value_dim: int
    tiles: int

    def tile(self, index: int) -> bytes:
        if type(index) is not int or not 0 <= index < self.tiles:
            raise ValueError("tile index outside packed values")
        size = self.value_dim * 64
        return self.payload[index * size:(index + 1) * size]


def pack_values(value: torch.Tensor) -> PackedValues:
    """[key, feature] -> [key_tile, feature, key_lane], little-endian FP32.

    Dimensions 16/64/128; tail keys are +0. Empty KV has one zero tile, matching
    the RTL's explicit empty context. Conversion, quantization and device transfer
    are caller decisions. Include this packing cost in host end-to-end timing.
    This does not allocate/upload device memory or submit an attention task.
    """
    if not isinstance(value, torch.Tensor):
        raise TypeError("expected a torch Tensor")
    if value.device.type != "cpu" or value.dtype != torch.float32 or value.ndim != 2:
        raise ValueError("expected CPU float32 [key, feature] tensor")
    length, dim = value.shape
    if dim not in (16, 64, 128) or length > 0xffffffff:
        raise ValueError("unsupported value dimension or KV length")
    if not torch.isfinite(value).all():
        raise ValueError("non-finite V is unsupported")
    if ((value != 0) & (value.abs() < torch.finfo(torch.float32).tiny)).any():
        raise ValueError("subnormal V is unsupported by the current PV contract")
    tiles = max(1, (length + 15) // 16)
    padded = torch.zeros((tiles * 16, dim), dtype=torch.float32)
    padded[:length] = value.detach()
    packed = padded.reshape(tiles, 16, dim).transpose(1, 2).contiguous()
    payload = packed.numpy().astype('<f4', copy=False).tobytes(order='C')
    return PackedValues(payload, length, dim, tiles)
