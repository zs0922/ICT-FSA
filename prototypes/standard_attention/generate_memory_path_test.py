"""Real core + generated xbar/yanker/startup gate; XDMA idle in this stage."""
import re,sys
from pathlib import Path
rtl,core,out=map(Path,sys.argv[1:4])
contention=len(sys.argv)==5 and sys.argv[4] in ("--read-contention", "--rw-contention", "--full-path", "--startup-path")
write_contention=len(sys.argv)==5 and sys.argv[4] in ("--rw-contention", "--full-path", "--startup-path")
full_path=len(sys.argv)==5 and sys.argv[4] in ("--full-path", "--startup-path")
startup_path=len(sys.argv)==5 and sys.argv[4]=="--startup-path"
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
lines=['module nm37_memory_attention('+','.join(f'{d} {w} {n}' for n,(d,w) in cp.items())+(',output logic xd_done, read_overlap' if contention else '')+(',output logic xd_write_done, write_overlap' if write_contention else '')+(',input logic apb_clock, apb_complete, output logic startup_ready, apb_reset_n, axi_reset_n' if startup_path else '')+');']
if contention:
 for n,(d,w) in mods['AXI4Xbar'].items():
  if n.startswith('auto_anon_in_0_'):lines.append(f'wire {w} xd_{n[15:]};')
mem={n for n in cp if re.match(r'^(aw|ar|w|b|r)_',n)}
for n in mem:lines.append(f'wire {cp[n][1]} core_{n};')
def inst(name,connections):lines.append(name+' '+name+'_inst('+','.join(f'.{n}({v})' for n,v in connections.items())+');')
if not full_path:
 inst('axi_control_attention',{n:('core_'+n if n in mem else n) for n in cp})
else:
 bp=ports((rtl/'AXI4Buffer.sv').read_text(),'AXI4Buffer')
 ap=ports((rtl/'AXI4StandardAttention.sv').read_text(),'AXI4StandardAttention')
 for n,(d,w) in bp.items():
  if n.startswith('auto_out_'):lines.append(f'wire {w} ctrl_{n[9:]};')
 bc={}
 for n,(d,w) in bp.items():
  if n in ('clock','reset'):v='clk' if n=='clock' else 'reset'
  elif n.startswith('auto_out_'):v='ctrl_'+n[9:]
  else:
   suffix=n[8:]
   v='s_'+suffix.replace('_bits_addr','_address').replace('_bits_','_')
   if suffix.endswith('_bits_prot'):v="3'b0"
   elif suffix.endswith('_bits_addr'):v+='[31:0]'
  bc[n]=v
 inst('AXI4Buffer',bc)
 ac={}
 for n,(d,w) in ap.items():
  if n in ('clock','reset'):v='clk' if n=='clock' else 'reset'
  elif n.startswith('auto_config_in_'):v='ctrl_'+n[15:]
  else:
   suffix=n[13:];v='core_'+suffix.replace('_bits_addr','_address').replace('_bits_','_')
   if suffix.endswith('_bits_addr'):v+='[33:0]'
  ac[n]=v
 inst('AXI4StandardAttention',ac)
 lines += ["assign core_aw_address[63:34]=0;", "assign core_ar_address[63:34]=0;", "assign s_b_id=0;", "assign s_r_id=0;"]
 for signal in ('initialized','busy','tile_done','protocol_error','done_job_id'):
  lines.append(f'assign {signal}=AXI4StandardAttention_inst.core.{signal};')
 for channel in ('aw','ar'):
  lines.append(f"always @(posedge clk) if (!reset && s_{channel}_valid) assert(s_{channel}_address[63:32]==0 && s_{channel}_id==0 && s_{channel}_len==0 && s_{channel}_size==2);")

for name,prefix in [('AXI4Xbar','auto_anon_out_'),('AXI4UserYanker','auto_out_')]:
 for n,(d,w) in mods[name].items():
  if n.startswith(prefix):lines.append(f'wire {w} '+('x_' if name=='AXI4Xbar' else 'y_')+n[len(prefix):]+';')
def scalar(s):return s.replace('_bits_addr','_address').replace('_bits_','_')
connections={}
for n,(d,w) in mods['AXI4Xbar'].items():
 if n in ('clock','reset'):v='clk' if n=='clock' else 'reset'
 elif n.startswith('auto_anon_out_'):v='x_'+n[len('auto_anon_out_'):]
 elif n.startswith('auto_anon_in_0_'):
  v='xd_'+n[15:] if contention else ("'0" if d=='input' else '')
 else:
  s=n[len('auto_anon_in_1_'):];v='core_'+scalar(s)
  if s.endswith('_bits_addr'):v+='[33:0]'
 connections[n]=v
inst('AXI4Xbar',connections)
inst('AXI4UserYanker',{n:('clk' if n=='clock' else 'reset' if n=='reset' else ('x_'+n[8:] if n.startswith('auto_in_') else 'y_'+n[9:])) for n in mods['AXI4UserYanker']})
connections={}
for n,(d,w) in mods['HBMAXIStartupGate'].items():
 if n=='io_enable':v='startup_ready' if startup_path else 'initialized'
 elif n.startswith('io_in_'):v='y_'+n[6:]
 else:
  s=n[7:];v=scalar(s)
  if contention and (s.startswith(('ar_','r_')) or write_contention):
   v='raw_'+s
   lines.append(f'wire {w} {v};')
  elif s in ('b_bits_id','r_bits_id'):v="{3'b100,"+v+'}'
  elif s in ('aw_bits_id','ar_bits_id'):
   v='gate_'+s;lines.append(f'wire [4:0] {v};');lines.append(f'assign {scalar(s)} = {v}[1:0];')
   lines.append(f'always @(posedge clk) if (!reset && {s[:2]}_valid) assert ({v}[4:2] == 3\'b100);')
  elif s.endswith('_bits_addr'):
   v='gate_'+s;lines.append(f'wire [33:0] {v};');lines.append(f'assign {scalar(s)} = {{30\'b0,{v}}};')
 connections[n]=v
inst('HBMAXIStartupGate',connections)
if contention:
 for n,(d,w) in mods['AXI4Xbar'].items():
  if not n.startswith('auto_anon_in_0_') or d!='input':continue
  suffix=n[15:]
  if suffix.startswith(('ar_','r_')) or write_contention:continue
  lines.append(f"assign xd_{suffix} = '0;")
 lines += ["assign xd_ar_bits_addr=34'h0f000000;", "assign xd_ar_bits_len=0;", "assign xd_ar_bits_size=5;", "assign xd_ar_bits_burst=1;",
           "assign ar_address={30'b0,raw_ar_bits_addr};", "assign ar_id=raw_ar_bits_id[1:0];", "assign ar_len=raw_ar_bits_len;", "assign ar_size=raw_ar_bits_size;", "assign ar_burst=raw_ar_bits_burst;"]
 conn={'clk':'clk','reset':'reset','enable':'initialized','done':'xd_done','overlap':'read_overlap',
       'xd_ar_valid':'xd_ar_valid','xd_ar_ready':'xd_ar_ready','xd_ar_id':'xd_ar_bits_id','xd_echo':'xd_ar_bits_echo_real_last',
       'xd_r_valid':'xd_r_valid','xd_r_ready':'xd_r_ready','xd_r_id':'xd_r_bits_id','xd_r_data':'xd_r_bits_data','xd_r_resp':'xd_r_bits_resp','xd_r_last':'xd_r_bits_last','xd_r_echo':'xd_r_bits_echo_real_last',
       'mem_ar_valid':'raw_ar_valid','mem_ar_ready':'raw_ar_ready','mem_ar_id':'raw_ar_bits_id','mem_ar_addr':'raw_ar_bits_addr','mem_ar_len':'raw_ar_bits_len',
       'mem_r_valid':'raw_r_valid','mem_r_ready':'raw_r_ready','mem_r_id':'raw_r_bits_id','mem_r_data':'raw_r_bits_data','mem_r_resp':'raw_r_bits_resp','mem_r_last':'raw_r_bits_last',
       'host_ar_valid':'ar_valid','host_ar_ready':'ar_ready','host_r_valid':'r_valid','host_r_ready':'r_ready','host_r_id':'r_id','host_r_data':'r_data','host_r_resp':'r_resp','host_r_last':'r_last'}
 inst('nm37_read_contention_fixture',conn)
 lines.append("always @(posedge clk) if (!reset && ar_valid) assert(raw_ar_bits_id[4:2]==3'b100);")
if write_contention:
 lines += ["assign xd_aw_bits_addr=34'h0f001000;", "assign xd_aw_bits_len=0;", "assign xd_aw_bits_size=5;", "assign xd_aw_bits_burst=1;", "assign xd_w_bits_strb=32'hffffffff;", "assign xd_w_bits_last=1;",
           "assign aw_address={30'b0,raw_aw_bits_addr};", "assign aw_id=raw_aw_bits_id[1:0];", "assign aw_len=raw_aw_bits_len;", "assign aw_size=raw_aw_bits_size;", "assign aw_burst=raw_aw_bits_burst;", "assign w_data=raw_w_bits_data;", "assign w_strb=raw_w_bits_strb;", "assign w_last=raw_w_bits_last;"]
 conn={'clk':'clk','reset':'reset','enable':'initialized','done':'xd_write_done','overlap':'write_overlap',
       'xd_aw_valid':'xd_aw_valid','xd_aw_ready':'xd_aw_ready','xd_aw_id':'xd_aw_bits_id','xd_echo':'xd_aw_bits_echo_real_last',
       'xd_w_valid':'xd_w_valid','xd_w_ready':'xd_w_ready','xd_w_data':'xd_w_bits_data',
       'xd_b_valid':'xd_b_valid','xd_b_ready':'xd_b_ready','xd_b_id':'xd_b_bits_id','xd_b_resp':'xd_b_bits_resp','xd_b_echo':'xd_b_bits_echo_real_last',
       'mem_aw_valid':'raw_aw_valid','mem_aw_ready':'raw_aw_ready','mem_aw_id':'raw_aw_bits_id','mem_aw_addr':'raw_aw_bits_addr','mem_aw_len':'raw_aw_bits_len',
       'mem_w_valid':'raw_w_valid','mem_w_ready':'raw_w_ready','mem_w_data':'raw_w_bits_data','mem_w_strb':'raw_w_bits_strb','mem_w_last':'raw_w_bits_last',
       'mem_b_valid':'raw_b_valid','mem_b_ready':'raw_b_ready','mem_b_id':'raw_b_bits_id','mem_b_resp':'raw_b_bits_resp',
       'host_aw_valid':'aw_valid','host_aw_ready':'aw_ready','host_w_valid':'w_valid','host_w_ready':'w_ready','host_b_valid':'b_valid','host_b_ready':'b_ready','host_b_id':'b_id','host_b_resp':'b_resp'}
 inst('nm37_write_contention_fixture',conn)
 lines.append("always @(posedge clk) if (!reset && aw_valid) assert(raw_aw_bits_id[4:2]==3'b100);")
if startup_path:
 inst('HBMStartupControl',{'io_apbClock':'apb_clock','io_axiClock':'clk','io_reset':'reset','io_apbComplete':'apb_complete','io_apbResetN':'apb_reset_n','io_axiResetN':'axi_reset_n','io_trafficReady':'startup_ready'})
lines.append('endmodule');out.write_text('\n'.join(lines)+'\n')
