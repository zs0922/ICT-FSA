"""CPU-only semantic cache for adapter development; never a hardware fallback."""
import math
import torch
from reference import attention


class ReferenceKVCache:
    """Dense BHLD cache with a common sequence length across a batch per layer.

    Q/K must already have the model's position encoding and normalization.
    Each call appends and attends to a contiguous chunk at an explicit absolute
    position. Prefix padding, eviction, rollback, concurrent access and beam
    reordering are deliberately unsupported. Returned tensors never alias cache.
    """
    execution_backend = "cpu-semantic-reference"
    fpga_calls = 0

    def __init__(self, *, layers, batch, q_heads, kv_heads, head_dim, capacity,
                 dtype=torch.float32):
        values = (layers, batch, q_heads, kv_heads, head_dim, capacity)
        if any(type(x) is not int or x <= 0 for x in values):
            raise ValueError("Dimensions must be positive integers")
        if q_heads % kv_heads:
            raise ValueError("Q heads must be divisible by KV heads")
        if dtype not in (torch.float16, torch.bfloat16, torch.float32, torch.float64):
            raise ValueError("Unsupported floating dtype")
        self.layers, self.batch = layers, batch
        self.q_heads, self.kv_heads = q_heads, kv_heads
        self.head_dim, self.capacity, self.dtype = head_dim, capacity, dtype
        self._cache = [None] * layers

    def _check_layer(self, layer):
        if type(layer) is not int or not 0 <= layer < self.layers:
            raise ValueError("Invalid layer index")

    def length(self, layer):
        self._check_layer(layer)
        state = self._cache[layer]
        return 0 if state is None else state[0].shape[2]

    def snapshot(self, layer):
        """Return independent copies for inspection, or None for an empty layer."""
        self._check_layer(layer)
        state = self._cache[layer]
        return None if state is None else tuple(x.clone() for x in state)

    def clear(self, layer=None):
        if layer is None:
            self._cache = [None] * self.layers
        else:
            self._check_layer(layer)
            self._cache[layer] = None

    @torch.no_grad()
    def append_and_attend(self, layer, q, k, v, *, query_start, scale=None):
        """Validate, compute causal output, then commit the new KV atomically.

        query_start must equal this layer's existing length. q/k/v contain
        exactly the new positions (prefill, chunked prefill, or decode). On a
        validation/computation error the old cache remains unchanged.
        """
        old_length = self.length(layer)
        if type(query_start) is not int or query_start != old_length:
            raise ValueError("Append position must equal the layer's current length")
        if any(not isinstance(x, torch.Tensor) or x.ndim != 4 for x in (q, k, v)):
            raise ValueError("Expected BHLD tensors")
        n = q.shape[2]
        if n <= 0 or q.shape != (self.batch, self.q_heads, n, self.head_dim):
            raise ValueError("Invalid Q shape")
        expected = (self.batch, self.kv_heads, n, self.head_dim)
        if k.shape != expected or v.shape != expected:
            raise ValueError("New K/V must match query positions and configured shape")
        if any(x.device.type != 'cpu' or x.dtype != self.dtype for x in (q, k, v)):
            raise ValueError("CPU tensors with the configured dtype are required")
        if any(not torch.isfinite(x).all() for x in (q, k, v)):
            raise ValueError("Non-finite input")
        if old_length + n > self.capacity:
            raise ValueError("KV capacity exceeded; no eviction is supported")
        if scale is not None and (isinstance(scale, bool) or not isinstance(scale, (int, float)) or not math.isfinite(scale)):
            raise ValueError("Scale must be a finite scalar")
        old = self._cache[layer]
        if old is None:
            full_k, full_v = k.detach().clone(), v.detach().clone()
        else:
            full_k, full_v = torch.cat((old[0], k), dim=2), torch.cat((old[1], v), dim=2)
        output = attention(q, full_k, full_v, causal=True,
                           query_start=query_start, scale=scale)
        self._cache[layer] = (full_k, full_v)
        return output
