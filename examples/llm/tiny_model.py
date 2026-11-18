"""Deterministic random-weight NON-CAUSAL encoder. Not an autoregressive LLM."""
import numpy as np
import torch
from torch import nn

class TinyEncoder(nn.Module):
    def __init__(self,seed=17):
        super().__init__()
        with torch.random.fork_rng():
            torch.manual_seed(seed)
            self.embedding=nn.Embedding(32,32)
            self.position=nn.Parameter(torch.randn(256,32)*0.02)
            self.layers=nn.ModuleList([nn.ModuleDict({
                "ln1":nn.LayerNorm(32),"qkv":nn.Linear(32,96),
                "proj":nn.Linear(32,32),"ln2":nn.LayerNorm(32),
                "ff1":nn.Linear(32,64),"ff2":nn.Linear(64,32),
            }) for _ in range(2)])
            self.classifier=nn.Linear(32,8)
        self.eval()

    @torch.inference_mode()
    def forward(self,tokens,backend,trace=None):
        if tokens.ndim!=1 or tokens.numel()%16 or not 16<=tokens.numel()<=256:
            raise ValueError("Model tokens: 16..256, multiple of16")
        x=self.embedding(tokens)+self.position[:len(tokens)]
        for layer_index,layer in enumerate(self.layers):
            q,k,v=layer["qkv"](layer["ln1"](x)).chunk(3,dim=-1)
            heads=[]
            for head in range(2):
                arrays=[np.ascontiguousarray(a[:,head*16:(head+1)*16].numpy(),dtype=np.float16)
                        for a in (q,k,v)]
                output=backend.attention(*arrays,causal=False)
                if trace is not None:
                    trace.append(dict(layer=layer_index,head=head,q=arrays[0],k=arrays[1],v=arrays[2],output=output.copy()))
                heads.append(torch.from_numpy(output))
            x=x+layer["proj"](torch.cat(heads,dim=-1))
            x=x+layer["ff2"](torch.nn.functional.gelu(layer["ff1"](layer["ln2"](x))))
        return self.classifier(x.mean(dim=0))
