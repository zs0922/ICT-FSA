"""Prospective causal-prefix contract only; no backend change or FPGA execution."""
import unittest
import torch
from descriptor import TileDescriptor
from run_board_attention import reference


class CausalPrefixContractTests(unittest.TestCase):
    def test_visible_prefix_preserves_reference_and_descriptor_sequence(self):
        torch.set_num_threads(2)
        generator=torch.Generator().manual_seed(20261124)
        for d in (16,64,128):
            for nq,nk,start in ((17,33,0),(33,64,3),(7,19,32),(1,1024,1023),(3,0,0)):
                with self.subTest(dim=d,query=nq,kv=nk,start=start):
                    def values(n):return torch.randint(-8,9,(n,d),generator=generator).double()/8
                    q,k,v=values(nq),values(nk),values(nk)
                    full=reference(dict(q=q,k=k,v=v,query_start=start,causal=True))
                    pieces=[];job=0
                    for qi in range(0,nq,16):
                        rows=min(16,nq-qi)
                        visible=min(nk,start+qi+rows)
                        # Every removed key is strictly beyond every valid query row.
                        if visible<nk:self.assertGreater(visible,start+qi+rows-1)
                        pieces.append(reference(dict(q=q[qi:qi+rows],k=k[:visible],v=v[:visible],query_start=start+qi,causal=True)))
                        previous=None;context=job+1
                        for ki in range(0,max(1,visible),16):
                            job+=1
                            desc=TileDescriptor(job,context,context,d,d,start+qi,start+nq,ki,visible,
                                                ki==0,ki+16>=visible,True,0,8192,16384,0,24576)
                            desc.validate(previous);previous=desc
                        self.assertTrue(previous.last_tile)
                    torch.testing.assert_close(torch.cat(pieces),full,rtol=1e-12,atol=1e-12)

if __name__=='__main__':unittest.main()
