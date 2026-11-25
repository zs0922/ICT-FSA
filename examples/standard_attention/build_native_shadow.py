"""Build explicit interpreter-specific helper into a fresh directory; no device access."""
import argparse,hashlib,json,os,platform,subprocess,sys,sysconfig
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if platform.machine()!='x86_64' or sys.byteorder!='little':raise ValueError('x86_64 little-endian required')
    a.out.mkdir(parents=True,exist_ok=False)
    source=Path(__file__).with_name('native_shadow.c').resolve()
    dest=a.out/('_sa01_native'+sysconfig.get_config_var('EXT_SUFFIX'))
    command=[os.environ.get('CC','cc'),'-shared','-fPIC','-O2','-Wall','-Wextra','-Wno-unused-parameter',
             '-I'+sysconfig.get_path('include'),str(source),'-o',str(dest)]
    subprocess.run(command,check=True)
    record=dict(command=command,python=sys.version,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                binary_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),binary=str(dest.resolve()))
    (a.out/'build.json').write_text(json.dumps(record,indent=2)+'\n');print(dest.resolve())
if __name__=='__main__':main()
