from pathlib import Path
import os,subprocess,shutil,re,json
import numpy as np
root=Path(__file__).resolve().parent
old=root.parent/'noise-study-pJWJ'
configs={f'fixed_w{n}':dict(init_window_time=f'{n}.0') for n in [2,3,4,6,8]}
for name,chg in configs.items():
 folder=root/name;folder.mkdir();[(folder/f.name).write_bytes(f.read_bytes()) for f in (root.parent/'filter-study-r1/measured').glob('*.yaml')]
 cfg=folder/'estimator_config.yaml';s=cfg.read_text()
 for k,v in chg.items():
  s,n=re.subn(r'(?m)^('+k+r':\s*)[^\s#]+',lambda m:m[1]+v,s)
  assert n==1,(k,n)
 cfg.write_text(s)
 with (folder/'log.txt').open('w') as log:
  try: p=subprocess.run([old/'serial',cfg,root.parent/'filter-study-r1/fixed40.bin',folder/'state.csv'],stdout=log,stderr=subprocess.STDOUT,timeout=155);status=str(p.returncode)
  except subprocess.TimeoutExpired:status='timeout'
 result={'label':name,'args':chg,'status':status};d=np.atleast_1d(np.genfromtxt(folder/'state.csv',names=True,delimiter=','));result['n']=len(d)
 if len(d):
  stamp=d['stamp_s'];vec=np.stack([d[k]-d[k][0] for k in ['x','y','z']],axis=1)
  result.update(tfirst=float(stamp[0]),tlast=float(stamp[-1]),span=float(stamp[-1]-stamp[0]),finite=bool(np.isfinite(vec).all()),maxxyz=np.max(abs(vec),axis=0).tolist(),endxyz=vec[-1].tolist(),msckf=int((d['msckf_points']>0).sum()),max_speed=float(np.sqrt(sum(d[k]**2 for k in ['vx','vy','vz'])).max()))
 if len(d): 
  time0=1795429958.195722
  ii=np.flatnonzero(stamp-time0<=55)
  xyz=np.stack([d[k] for k in ['x','y','z']],axis=1)
  result.update(peak55=np.max(abs(xyz[ii]-xyz[0]),axis=0).tolist(),bias_g_initial=[float(d[k][0]) for k in ['bgx','bgy','bgz']],bias_a_initial=[float(d[k][0]) for k in ['bax','bay','baz']])
 print(json.dumps(result),flush=True)
(root/'FIXED_FINISHED').touch()
