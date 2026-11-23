"""Check generated hardware structure; not timing or interconnect simulation."""
import argparse,collections,hashlib,json,re
from pathlib import Path

def strip_comments(text):
    return re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/',
                  lambda m: m[0] if m[0].startswith('"') else ' ',text,flags=re.S)

def normalized(path):
    return re.sub(r'\s+',' ',strip_comments(path.read_text())).strip()

def graph(directory):
    modules={}
    for p in sorted(directory.glob('*.sv')):
        text=strip_comments(p.read_text())
        for m in re.finditer(r'\bmodule\s+(\w+)\b(.*?)\bendmodule\b',text,re.S):
            if m[1] in modules:raise AssertionError('duplicate module '+m[1])
            modules[m[1]]=m[2]
    edges={}
    for name,body in modules.items():
        # Remove strings before scanning module instance tokens.
        t=re.findall(r'[A-Za-z_$][\w$]*|[^\s]',re.sub(r'"(?:\\.|[^"\\])*"','""',body))
        children=collections.Counter()
        for i,word in enumerate(t):
            if word not in modules:continue
            j=i+1
            if j<len(t) and t[j]=='#':
                j+=1
                assert t[j]=='('
                depth=1;j+=1
                while depth:
                    depth+=(t[j]=='(')-(t[j]==')');j+=1
            if j+1<len(t) and re.fullmatch(r'[A-Za-z_$][\w$]*',t[j]) and t[j+1]=='(':
                children[word]+=1
        edges[name]=children
    counts=collections.Counter()
    def visit(name,mult,stack):
        assert name not in stack,'recursive hierarchy'
        counts[name]+=mult
        for child,n in edges[name].items():visit(child,mult*n,stack+(name,))
    visit('NM37FPGATestHarness',1,())
    return counts

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('directory',type=Path);a=ap.parse_args();root=a.directory
    b={p.name:normalized(p) for p in (root/'baseline/rtl').glob('*.sv')}
    l={p.name:normalized(p) for p in (root/'legacy/rtl').glob('*.sv')}
    changed=[name for name in sorted(b.keys()|l.keys()) if b.get(name)!=l.get(name)]
    reordered=[]
    for name in changed[:]:
        # The harness changed construction order only. Permit exact whole-item
        # reordering in this structural module, never in procedural RTL.
        if name=='ClockSinkDomain.sv' and name in b and name in l:
            assert not re.search(r'\b(always|always_ff|always_comb|initial|function|task)\b',b[name]+l[name])
            if collections.Counter(x.strip() for x in b[name].split(';'))==collections.Counter(x.strip() for x in l[name].split(';')):
                reordered.append(name);changed.remove(name)
    assert not changed, 'default legacy RTL changed: '+str(changed)
    legacy=graph(root/'legacy/rtl');standard=graph(root/'standard/rtl')
    assert legacy['AXI4FSA']==1 and legacy['SystolicArray']==1
    assert not legacy['axi_control_attention']
    assert standard['AXI4StandardAttention']==1 and standard['axi_control_attention']==1
    assert standard['ICTStandardAttention_SystolicArray']==1 and standard['ICTStandardAttention_PE']==256
    assert not standard['AXI4FSA'] and not standard['SystolicArray'] and not standard['AutonomousAttentionParts']
    cfg=json.loads((root/'standard/design.StandardAttentionConfig.json').read_text())
    assert cfg['memory_data_bits']==256 and cfg['memory_address_bits']==34 and cfg['local_memory_id_bits']==2
    adapter=strip_comments((root/'standard/rtl/AXI4StandardAttention.sv').read_text())
    xdma=strip_comments((root/'standard/rtl/CustomXDMA.sv').read_text())
    # A lost Fragmenter echo used to eliminate the entire control B path.
    # Require live adapter ports, not just a correctly sized address interface.
    for port in ('auto_config_in_b_valid', 'auto_config_in_b_ready', 'auto_config_in_b_bits_resp'):
        assert port in adapter.split(');',1)[0], 'missing control response port: '+port
    assert not re.search(r"\.s_b_ready\s*\(1'h1\)",adapter), 'core B ready incorrectly tied high'
    assert not re.search(r"\.s_b_resp\s*\(\s*\)",adapter), 'core BRESP discarded'

    for field in ('aw','ar'):
        assert re.search(r'input\s+\[31:0\]\s+auto_config_in_'+field+'_bits_addr',adapter)
        assert re.search(r'output\s+\[31:0\]\s+auto_master_lite_out_'+field+'_bits_addr',xdma)
    result={'legacy_hardware_text_equal_allowing_structural_item_order':True,'structural_reordered_files':reordered,'legacy_sv_files':len(l),'standard_instantiated_counts':dict(standard),'legacy_instantiated_counts':dict(legacy),'negotiated_config':cfg,'control_address_bits_checked_at_xdma_and_adapter':32,'scope':'elaboration and structure only; not full-interconnect runtime, synthesis or timing'}
    (root/'structural-review.json').write_text(json.dumps(result,indent=2)+'\n')
    print('PASS: default legacy RTL unchanged apart from structural declaration/instance ordering; standard has one core / one 16x16 PE array; XDMA and adapter control address32, memory256/address34/localID2')
if __name__=='__main__':main()
