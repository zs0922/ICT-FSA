"""Synthetic artifact corruption tests; no hardware access or board claim."""
import json
import tempfile
import unittest
from pathlib import Path
import torch
from compare_prefix_attention import compare
from run_board_attention import cases, reference, digest


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.paths = [Path(self.tmp.name)/x for x in ('full','prefix')]
        for path, mode in zip(self.paths, (False,True)):
            path.mkdir(); samples=list(cases())
            torch.save(samples,path/'inputs.pt')
            torch.save({c['name']:reference(c).float() for c in samples},path/'outputs.pt')
            records=[]
            for c in samples:
                n=sum(max(1,(min(len(c['k']),c['query_start']+qi+min(16,len(c['q'])-qi))+15)//16)
                      if mode and c['causal'] else max(1,(len(c['k'])+15)//16)
                      for qi in range(0,len(c['q']),16))
                records.append(dict(name=c['name'],trace=dict(execution='xdma-sa01-unverified-image',
                                      submitted_tiles=n,completed_tiles=n)))
            self.write(path,'cases.json',records)
            self.write(path,'summary.json',dict(status='attention_smoke_pass',cases=8))
            self.write(path,'provenance.json',dict(dry_run=False,causal_prefix=mode,
                inputs_sha256=digest(path/'inputs.pt'),bitstream_sha256_operator_confirmed='fixture',
                device='fixture',bdf='fixture',workspace=[0,24576],source_hashes={'fixture':'same'},mmio_sha256='fixture'))
    def write(self,path,name,obj):
        (path/name).write_text(json.dumps(obj))
    def test_pair(self):
        result=compare(*self.paths)
        self.assertEqual(result['status'],'paired_attention_pass')
        self.assertFalse(result['performance_acceptance'])
        self.assertEqual(sum(c['full_tiles']-c['prefix_tiles'] for c in result['cases']),3)
    def test_bad_evidence(self):
        for field,value in [('dry_run',True),('causal_prefix',False),('bdf','different'),('source_hashes',{})]:
            with self.subTest(field=field):
                path=self.paths[1]; original=json.loads((path/'provenance.json').read_text())
                self.write(path,'provenance.json',dict(original,**{field:value}))
                with self.assertRaises(ValueError):compare(*self.paths)
                self.write(path,'provenance.json',original)
    def test_incomplete(self):
        path=self.paths[1]; records=json.loads((path/'cases.json').read_text())
        records[0]['trace']['completed_tiles']=0
        self.write(path,'cases.json',records)
        with self.assertRaises(RuntimeError):compare(*self.paths)
    def test_output_corruption(self):
        path=self.paths[1]; outputs=torch.load(path/'outputs.pt',weights_only=True)
        name=next(iter(outputs)); outputs[name][0,0]+=0.00001
        torch.save(outputs,path/'outputs.pt')
        with self.assertRaisesRegex(ValueError,'output differs'):compare(*self.paths)

if __name__=='__main__':
    torch.set_num_threads(1);unittest.main()
