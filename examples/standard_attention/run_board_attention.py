"""SA01 attention bring-up before pretrained models; no programming/reset/retry/fallback."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import torch
from backend import AttentionBackend
from xdma_transport import XDMATransport

MIXED_LIMIT = 0.002  # Same mixed metric used by the independent RTL tile checker.


def cases():
    generator = torch.Generator().manual_seed(20261123)
    shapes = [(f'd{d}-prefill-tail', 17, 17, d, 0, True) for d in (16,64,128)]
    shapes += [(f'd{d}-decode', 1, 33, d, 32, True) for d in (16,64,128)]
    shapes += [('noncausal-unequal', 5, 19, 64, 0, False),
               ('empty-kv', 3, 0, 128, 0, True)]
    for name, nq, nk, dim, start, causal in shapes:
        def tensor(n, dtype):
            # Exact binary fractions: no accidental unsupported subnormals.
            return (torch.randint(-8,9,(n,dim),generator=generator).float()/8).to(dtype)
        yield dict(name=name, q=tensor(nq,torch.float16), k=tensor(nk,torch.float16),
                   v=tensor(nk,torch.float32), query_start=start, causal=causal)


def reference(case):
    q,k,v=(case[x].double() for x in ('q','k','v'))
    if not len(k):return torch.zeros((len(q),v.shape[1]),dtype=torch.float64)
    scores=q@k.T/math.sqrt(q.shape[1])
    if case['causal']:
        visible=torch.arange(len(k))[None,:] <= case['query_start']+torch.arange(len(q))[:,None]
        scores=scores.masked_fill(~visible,-torch.inf)
    return torch.softmax(scores,-1)@v


def check_result(case, output, trace, *, causal_prefix=False):
    if trace['execution']!='xdma-sa01-unverified-image':
        raise RuntimeError('non-XDMA evidence rejected; no fallback allowed')
    expected=((len(case['q'])+15)//16)*max(1,(len(case['k'])+15)//16)
    if causal_prefix and case['causal']:
        expected=sum(max(1,(min(len(case['k']),case['query_start']+qi+min(16,len(case['q'])-qi))+15)//16)
                     for qi in range(0,len(case['q']),16))
    if trace['submitted_tiles']!=expected or trace['completed_tiles']!=expected:
        raise RuntimeError('unexpected or incomplete tile dispatches')
    ref=reference(case)
    if output.shape!=ref.shape or not torch.isfinite(output).all():
        raise RuntimeError('invalid output shape or nonfinite output')
    diff=(output.double()-ref).abs()
    metrics={'max_absolute_error':float(diff.max()),
             'max_mixed_error':float((diff/(1+ref.abs())).max()),'mixed_limit':MIXED_LIMIT}
    return metrics, metrics['max_mixed_error']<=MIXED_LIMIT


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bitstream',type=Path,required=True)
    p.add_argument('--confirm-loaded-bit-sha256',required=True)
    p.add_argument('--exclusive-device-and-workspace',action='store_true')
    p.add_argument('--device',required=True);p.add_argument('--bdf',required=True)
    p.add_argument('--mmio-module',type=Path,required=True)
    p.add_argument('--workspace-base',type=lambda s:int(s,0),required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--dry-run',action='store_true')
    p.add_argument('--causal-prefix',action='store_true',help='experimental visible-prefix schedule; separate evidence required')
    a=p.parse_args(argv)
    if not a.exclusive_device_and_workspace:raise ValueError('exclusive ownership required')
    if len(a.confirm_loaded_bit_sha256)!=64 or digest(a.bitstream)!=a.confirm_loaded_bit_sha256:
        raise ValueError('bitstream hash differs from operator assertion')
    if not a.mmio_module.is_file():raise ValueError('missing explicit MMIO module')
    if a.workspace_base<0 or a.workspace_base%32 or a.workspace_base+24576>256*1024*1024:
        raise ValueError('invalid exclusive workspace')
    a.out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(1)
    samples=list(cases());torch.save(samples,a.out/'inputs.pt')
    provenance={'scope':'attention bring-up; not model or performance acceptance',
        'dry_run':a.dry_run,'causal_prefix':a.causal_prefix,'bitstream_sha256_operator_confirmed':a.confirm_loaded_bit_sha256,
        'loaded_image_authenticated':False,'device':a.device,'bdf':a.bdf,
        'workspace':[a.workspace_base,a.workspace_base+24576],
        'source_hashes':{x:digest(Path(__file__).with_name(x)) for x in
                       ('run_board_attention.py','backend.py','mmio.py','descriptor.py',
                        'xdma_transport.py','qk_layout.py','value_layout.py','output_layout.py')},
        'mmio_sha256':digest(a.mmio_module),'inputs_sha256':digest(a.out/'inputs.pt')}
    (a.out/'provenance.json').write_text(json.dumps(provenance,indent=2)+'\n')
    transport=None;records=[];outputs={};summary={'status':'running'}
    try:
        if a.dry_run:
            for c in samples:reference(c)
            summary={'status':'dry_run_complete','device_access':False,'fpga_calls':0,'cases':len(samples)}
            return
        transport=XDMATransport(device=a.device,bdf=a.bdf,mmio_module=a.mmio_module,
            workspace_base=a.workspace_base,workspace_limit=a.workspace_base+24576)
        backend=AttentionBackend(transport,workspace_base=a.workspace_base,workspace_limit=a.workspace_base+24576,causal_prefix=a.causal_prefix)
        for c in samples:
            output,trace=backend.attention(c['q'],c['k'],c['v'],query_start=c['query_start'],causal=c['causal'])
            outputs[c['name']]=output
            metrics,passed=check_result(c,output,trace,causal_prefix=a.causal_prefix)
            records.append({'name':c['name'],'trace':trace,'metrics':metrics,'passed':passed})
            print(json.dumps(records[-1]),flush=True)
            if not passed:raise RuntimeError('numerical threshold exceeded; stop without retry')
        summary={'status':'attention_smoke_pass','cases':len(records),'device_access':True,
                 'hardware_execution_seconds':None,'model_acceptance':False,
                 'note':'control wait includes host polling; not a hardware cycle measurement'}
    except BaseException as exc:
        summary={'status':'failed','error':repr(exc),'workspace_reusable':False,
                 'recovery':'retain workspace; establish quiescence before another run; no automatic reset/retry'}
        raise
    finally:
        torch.save(outputs,a.out/'outputs.pt')
        (a.out/'cases.json').write_text(json.dumps(records,indent=2)+'\n')
        (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
        if transport is not None:transport.close()

if __name__=='__main__':main()
