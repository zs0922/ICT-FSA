"""Real SIGINT delivery to a software-only child; never opens XDMA hardware."""
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import time
import unittest


def worker(stage, prefix):
    import torch
    from backend import AttentionBackend
    from test_backend import EmulatedTransport
    torch.set_num_threads(1)
    signal.signal(signal.SIGINT, signal.default_int_handler)
    t=EmulatedTransport()
    b=AttentionBackend(t,workspace_base=0,workspace_limit=24576,causal_prefix=prefix)
    q=torch.ones(1,4,1,16).half();k=torch.ones(1,1,1,16).half()
    events=[]
    def await_signal():
        print('READY',flush=True)
        time.sleep(30)
        raise AssertionError('SIGINT did not arrive')
    def wrap(name,original):
        def call(*args):
            events.append((name,args[0]))
            before=((stage=='upload' and name=='upload' and t.starts==2)
                or (stage=='shadow' and name=='write32' and args[0]==0x9080 and t.starts==2)
                or (stage=='poll' and name=='read32' and args[0]==0x9008 and t.starts==3)
                or (stage=='download' and name=='download' and t.starts==3))
            if before:await_signal()
            result=original(*args)
            if stage=='start' and name=='write32' and args==(0x900c,1) and t.starts==3:await_signal()
            return result
        return call
    for name in ('upload','write32','read32','download'):
        setattr(t,name,wrap(name,getattr(t,name)))
    caught=False
    try:b.grouped_attention(q,k,k.float())
    except KeyboardInterrupt:caught=True
    assert caught and b.poisoned and not b.lock.locked()
    assert t.starts==(2 if stage in ('upload','shadow') else 3)
    if stage in ('start','poll'):assert b.port.poisoned and b.port.inflight.job_id==3
    previous=list(events)
    for again in (lambda:b.grouped_attention(q,k,k.float()),lambda:b.attention(q[0,0],k[0,0],k[0,0].float())):
        try:again()
        except RuntimeError:pass
        else:raise AssertionError('poisoned session reused')
    assert events==previous
    print(json.dumps(dict(status='contained',stage=stage,prefix=prefix,starts=t.starts,
                          no_later_io=True,hardware_access=False)),flush=True)


@unittest.skipUnless(os.name=='posix','POSIX signals required')
class Tests(unittest.TestCase):
    def test_external_sigint_at_each_transport_boundary(self):
        for prefix in (False,True):
            for stage in ('upload','shadow','start','poll','download'):
                with self.subTest(prefix=prefix,stage=stage):
                    p=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),'--worker',stage,str(int(prefix))],
                                       stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,start_new_session=True)
                    try:
                        self.assertTrue(select.select([p.stdout],[],[],30)[0],'child readiness timeout')
                        self.assertEqual(p.stdout.readline().strip(),'READY')
                        os.kill(p.pid,signal.SIGINT)
                        out,err=p.communicate(timeout=15)
                        self.assertEqual(p.returncode,0,err)
                        result=json.loads(out)
                        self.assertEqual(result['status'],'contained');self.assertTrue(result['no_later_io'])
                        self.assertFalse(result['hardware_access'])
                    finally:
                        if p.poll() is None:p.kill();p.communicate(timeout=10)
                        p.stdout.close();p.stderr.close()


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--worker':worker(sys.argv[2],bool(int(sys.argv[3])))
    else:unittest.main()
