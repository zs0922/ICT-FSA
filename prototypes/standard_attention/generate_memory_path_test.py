"""Real core + generated xbar/yanker/startup gate; XDMA idle in this stage."""
import re,sys
from pathlib import Path
rtl,core,out=map(Path,sys.argv[1:])
def ports(text,name,parameter=False):
 text=re.sub(r'//[^\n]*','',text)
 pattern=r'\)\s*\((.*?)\);' if parameter else r'module\s+'+name+r'\s*\((.*?)\);'
 header=re.search(pattern,text,re.S)[1]; result={}; direction=width=None
 for item in header.split(','):
  m=re.fullmatch(r'\s*(?:(input|output)\s*(?:logic\s*)?(\[[^\]]+\])?\s*)?(\w+)\s*',item);assert m,item
  if m[1]:direction,width=m[1],m[2] or ''
  result[m[3]]=(direction,width)
 return result
cp=ports(core.read_text(),'axi_control_attention',True)
mods={n:ports((rtl/(n+'.sv')).read_text(),n) for n in ('AXI4Xbar','AXI4UserYanker','HBMAXIStartupGate')}
lines=['module nm37_memory_attention('+','.join(f'{d} {w} {n}' for n,(d,w) in cp.items())+');']
mem={n for n in cp if re.match(r'^(aw|ar|w|b|r)_',n)}
for n in mem:lines.append(f'wire {cp[n][1]} core_{n};')
def inst(name,connections):lines.append(name+' '+name+'_inst('+','.join(f'.{n}({v})' for n,v in connections.items())+');')
inst('axi_control_attention',{n:('core_'+n if n in mem else n) for n in cp})
for name,prefix in [('AXI4Xbar','auto_anon_out_'),('AXI4UserYanker','auto_out_')]:
 for n,(d,w) in mods[name].items():
  if n.startswith(prefix):lines.append(f'wire {w} '+('x_' if name=='AXI4Xbar' else 'y_')+n[len(prefix):]+';')
def scalar(s):return s.replace('_bits_addr','_address').replace('_bits_','_')
connections={}
for n,(d,w) in mods['AXI4Xbar'].items():
 if n in ('clock','reset'):v='clk' if n=='clock' else 'reset'
 elif n.startswith('auto_anon_out_'):v='x_'+n[len('auto_anon_out_'):]
 elif n.startswith('auto_anon_in_0_'):v="'0" if d=='input' else ''
 else:
  s=n[len('auto_anon_in_1_'):];v='core_'+scalar(s)
  if s.endswith('_bits_addr'):v+='[33:0]'
 connections[n]=v
inst('AXI4Xbar',connections)
inst('AXI4UserYanker',{n:('clk' if n=='clock' else 'reset' if n=='reset' else ('x_'+n[8:] if n.startswith('auto_in_') else 'y_'+n[9:])) for n in mods['AXI4UserYanker']})
connections={}
for n,(d,w) in mods['HBMAXIStartupGate'].items():
 if n=='io_enable':v='initialized'
 elif n.startswith('io_in_'):v='y_'+n[6:]
 else:
  s=n[7:];v=scalar(s)
  if s in ('b_bits_id','r_bits_id'):v="{3'b100,"+v+'}'
  elif s in ('aw_bits_id','ar_bits_id'):
   v='gate_'+s;lines.append(f'wire [4:0] {v};');lines.append(f'assign {scalar(s)} = {v}[1:0];')
   lines.append(f'always @(posedge clk) if (!reset && {s[:2]}_valid) assert ({v}[4:2] == 3\'b100);')
  elif s.endswith('_bits_addr'):
   v='gate_'+s;lines.append(f'wire [33:0] {v};');lines.append(f'assign {scalar(s)} = {{30\'b0,{v}}};')
 connections[n]=v
inst('HBMAXIStartupGate',connections)
lines.append('endmodule');out.write_text('\n'.join(lines)+'\n')
