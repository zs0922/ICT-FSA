"""Wrap actual elaborated AXI4Buffer + AXI4StandardAttention for control tests.
Memory is deliberately stalled: this test makes no compute or memory claim.
"""
import re, sys
from pathlib import Path
rtl, out = map(Path, sys.argv[1:])
def ports(name):
    s=(rtl/(name+'.sv')).read_text()
    s=re.sub(r'//[^\n]*','',s)
    header=re.search(r'module\s+'+name+r'\s*\((.*?)\);',s,re.S)[1]
    result={}; direction=width=None
    for item in header.split(','):
        m=re.fullmatch(r'\s*(?:(input|output)\s*(\[[^\]]+\])?\s*)?(\w+)\s*',item)
        assert m,item
        if m[1]: direction,width=m[1],m[2] or ''
        result[m[3]]=(direction,width)
    return result
b,a=ports('AXI4Buffer'),ports('AXI4StandardAttention')
external={k:v for k,v in b.items() if k in ('clock','reset') or k.startswith('auto_in_')}
lines=['module nm37_control_path('+',\n'.join(f'{d} {w} {n}' for n,(d,w) in external.items())+');']
for n,(d,w) in b.items():
    if n.startswith('auto_out_'):lines.append(f'wire {w} ctrl_{n[9:]};')
def connect(n):return n if n in external else 'ctrl_'+n[9:]
lines.append('AXI4Buffer buffer_inst('+','.join(f'.{n}({connect(n)})' for n in b)+');')
connections=[]
for n,(d,w) in a.items():
    if n in ('clock','reset'):v=n
    elif n.startswith('auto_config_in_'):
        suffix=n[len('auto_config_in_'):]
        assert 'auto_out_'+suffix in b,n
        v='ctrl_'+suffix
    else:
        assert n.startswith('auto_mem_out_'),n
        v="'0" if d=='input' else ''
    connections.append(f'.{n}({v})')
lines.append('AXI4StandardAttention attention_inst('+','.join(connections)+');\nendmodule')
out.write_text('\n'.join(lines)+'\n')
