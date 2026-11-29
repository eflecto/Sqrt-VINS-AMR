"""Preserve raw per-call samples and the measured software/environment fingerprints."""
from pathlib import Path
import hashlib, subprocess, platform, zipfile
root=Path(__file__).resolve().parent
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
with zipfile.ZipFile(root/'profiling.zip','w',zipfile.ZIP_DEFLATED) as z:
    for name in ['build_timing.py','measure.py','frozen.cpp','build_frozen.py','times.csv','frozen.csv','measure.log','linked.txt','StateHelper.cpp','runner.cpp','package.py']:
        z.write(root/name,name)
    for p in (root/'measurements').glob('*/*.txt'):
        z.write(p,p.relative_to(root))
    for p in (root/'measurements').glob('*/steps.csv'):
        z.write(p,p.relative_to(root))
    if (root/'inplace.csv').exists():
        for name in ['inplace.py','inplace.csv','inplace/StateHelper.cpp']:
            z.write(root/name,name)
        for p in (root/'inplace').glob('*/dx.bin'):
            z.write(p,p.relative_to(root))
    poses=[p for p in sorted((root/'measurements').glob('*/poses.csv'))]
    z.writestr('pose-hashes.txt',''.join(f'{digest(p)}  {p.relative_to(root)}\n' for p in poses))
    gov=Path('/sys/devices/system/cpu/cpu2/cpufreq/scaling_governor').read_text().strip()
    entries=[platform.platform(),'governor='+gov,'affinity=2','gcc='+subprocess.check_output(['c++','-dumpfullversion'],text=True).strip()]
    for n in ['timed-replay','libov_srvins_lib.so','frozen']:
        entries.append(f'{n} sha256={digest(root/n)}')
    z.writestr('environment.txt','\n'.join(entries)+'\n')

