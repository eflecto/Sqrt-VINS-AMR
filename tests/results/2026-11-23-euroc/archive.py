"""Bundle the data needed to audit and independently score the six runs."""
import hashlib, os, platform, subprocess, zipfile
from pathlib import Path
root=Path(__file__).resolve().parent
ws=Path.home()/'sqrtvins_ws'
src=ws/'src/sqrtVINS'
def digest(file):
    h=hashlib.sha256()
    with file.open('rb') as f:
        while block:=f.read(1024**2):h.update(block)
    return h.hexdigest()
def cmd(*args):
    return subprocess.check_output(args,text=True,cwd=src).strip()
with zipfile.ZipFile(root/'evidence.zip','w',compression=zipfile.ZIP_DEFLATED) as z:
    metadata=['platform='+platform.platform(),'model='+Path('/proc/device-tree/model').read_text().rstrip('\x00'),
              'upstream='+cmd('git','remote','get-url','origin'),'commit='+cmd('git','rev-parse','HEAD'),
              'gcc='+cmd('c++','-dumpfullversion'),'numpy='+cmd('python3','-c','import numpy;print(numpy.__version__)'),
              'governor='+Path('/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor').read_text().strip()]
    for name in ['libov_srvins_lib.so','replay']:
        metadata.append(name+' sha256='+digest(root/name))
    z.writestr('environment.txt','\n'.join(metadata)+'\n')
    z.writestr('porting.patch',cmd('git','diff','--','ov_srvins/src/initializer/dynamic/DynamicInitializer.cpp','ov_srvins/src/ros'))
    for name in ['results.json','evaluate.py','build.py','acquire.py','step.cpp','replay.cpp','run.py','archive.py','control.py','datasets/source.txt','download.log','run.log']:
        z.write(root/name,name)
    for file in (root/'config').glob('*.yaml'):z.write(file,'config/'+file.name)
    for file in (root/'runs').glob('*/*'):
        if file.is_file() and file.suffix in ('.csv','.txt'):z.write(file,file.relative_to(root))
    for file in (root/'control-static-medium').rglob('*'):
        if file.is_file():z.write(file,file.relative_to(root))
    for seq in (root/'datasets').glob('V1_*'):
        z.write(seq/'checked.txt',f'datasets/{seq.name}/checked.txt')
        gt=next(seq.rglob('state_groundtruth_estimate0/data.csv'))
        z.writestr(f'datasets/{seq.name}/reference-sha256.txt',digest(gt)+'  state_groundtruth_estimate0/data.csv\n')

