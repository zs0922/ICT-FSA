"""Decode an acknowledged experimental output tile; no device calls or fallback."""
import numpy as np
import torch


def unpack_output(payload: bytes, value_dim: int, *, completed: bool) -> torch.Tensor:
    """Little-endian [feature, 16 query lanes] -> owned CPU FP32 [16, feature].

    Caller must establish successful whole-job completion, including every AXI B
    response. This flag is an explicit API contract, not hardware authentication.
    Do not expose a partial tile after a failed task. Keep all query lanes here;
    query-range cropping and multi-tile assembly belong to the model adapter.
    """
    if completed is not True:
        raise ValueError("output requires successful whole-job write completion")
    if type(value_dim) is not int or value_dim not in (16, 64, 128):
        raise ValueError("unsupported value dimension")
    if not isinstance(payload, bytes):
        raise TypeError("expected immutable bytes from a completed readback")
    if len(payload) != value_dim * 64:
        raise ValueError("output tile byte length mismatch")
    values = np.frombuffer(payload, dtype='<f4').reshape(value_dim, 16)
    if not np.isfinite(values).all():
        raise ValueError("non-finite attention output")
    # Native-endian, writable, independent storage; no alias to DMA/readback data.
    return torch.from_numpy(values.T.astype(np.float32, order='C', copy=True))
