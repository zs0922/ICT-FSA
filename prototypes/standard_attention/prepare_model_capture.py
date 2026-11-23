"""Validate pinned DeepSeek captures before any RTL replay is started."""
import hashlib
import json
from pathlib import Path
import sys

def prepare(root, output):
    manifest=json.loads((root/'manifest.json').read_text())
    lock=json.loads((Path(__file__).resolve().parents[2]/'examples/standard_attention/deepseek_snapshot.json').read_text())
    def require(ok,message):
        if not ok:raise ValueError(message)
    for key in ('repo','revision'):
        require(manifest.get(key)==lock[key], 'wrong pinned '+key)
    require(manifest.get('model_files')==lock['files'], 'wrong model/config/tokenizer hashes')
    require(manifest.get('model')=='deepseek-qwen','wrong model')
    require((manifest.get('num_layers'),manifest.get('num_query_heads'),manifest.get('num_kv_heads'))==(28,12,2),'wrong model dimensions')
    steps=manifest.get('steps');all_heads=manifest.get('all_heads')
    require(type(steps) is int and 1<=steps<=12 and type(all_heads) is bool,'invalid steps/heads')
    prompt=manifest.get('prompt_token_ids')
    require(isinstance(prompt,list) and len(prompt)==1 and isinstance(prompt[0],list) and len(prompt[0])>0,'invalid prompt')
    length=len(prompt[0]);require(length+steps-1<=16,'capture exceeds single-tile scope')
    heads=12 if all_heads else 1;cases=manifest.get('cases',[])
    require(len(cases)==28*heads*steps,'missing cases')
    rows=[]
    for i,c in enumerate(cases):
        step=i//(28*heads);qb=0 if step==0 else length+step-1;kv=length+step
        require(c.get('step')==step and c.get('layer')==(i//heads)%28,'case ordering mismatch')
        require(c.get('head_dim')==128 and (c.get('query_base'),c.get('query_end'),c.get('kv_length'))==(qb,kv,kv),'case shape mismatch')
        h=c.get('query_head');require(type(h) is int and 0<=h<12,'invalid query head')
        require((not all_heads or h==i%12) and c.get('kv_head')==h//6,'GQA mapping mismatch')
        require(set(c.get('hashes',{}))=={'q','k','v'},'missing tensor hashes')
        for kind,digest in c['hashes'].items():
            data=(root/f'case{i:02d}'/(kind+'_input.bin')).read_bytes()
            require(len(data)==16*128*4 and hashlib.sha256(data).hexdigest()==digest,'tensor size/hash mismatch')
        rows.append(f'{qb} {kv} {kv}\n')
    with output.open('x') as f:f.write(''.join(rows))
    return len(rows)

if __name__=='__main__':
    print('PASS: pinned capture cases=',prepare(Path(sys.argv[1]),Path(sys.argv[2])))
