from pathlib import Path
import os,subprocess,shutil,re,json
import numpy as np
root=Path(__file__).resolve().parent
old=root.parent/'noise-study-pJWJ'
common=dict(init_dyn_use='true',try_zupt='true',init_max_disparity='0.01',init_dyn_min_deg='-1',init_window_offset='0.1')
configs={'d05o10':dict(common,init_window_time='0.5'),'d1o10':dict(common,init_window_time='1.0'),'d2o10':dict(common,init_window_time='2.0'),'d3o10':dict(common,init_window_time='3.0'),'d15o08':dict(common,init_window_time='1.5',init_window_offset='0.08')}
for name,chg in configs.items():
 folder=root/name;shutil.copytree(Path.home()/'sqrtvins_ws/profiles/d435i-947122071240',folder)
 cfg=folder/'estimator_config.yaml';s=cfg.read_text()
 for k,v in chg.items():
  s,n=re.subn(r'(?m)^('+k+r':\s*)[^\s#]+',lambda m:m[1]+v,s)
  assert n==1,(k,n)
 cfg.write_text(s)
 with (folder/'log.txt').open('w') as log:
  try: p=subprocess.run([old/'serial',cfg,old/'laptop.bin',folder/'state.csv'],stdout=log,stderr=subprocess.STDOUT,timeout=155);status=str(p.returncode)
  except subprocess.TimeoutExpired:status='timeout'
 result={'label':name,'args':chg,'status':status};d=np.atleast_1d(np.genfromtxt(folder/'state.csv',names=True,delimiter=','));result['n']=len(d)
 if len(d):
  stamp=d['stamp_s'];vec=np.stack([d[k]-d[k][0] for k in ['x','y','z']],axis=1)
  result.update(tfirst=float(stamp[0]),tlast=float(stamp[-1]),span=float(stamp[-1]-stamp[0]),finite=bool(np.isfinite(vec).all()),maxxyz=np.max(abs(vec),axis=0).tolist(),endxyz=vec[-1].tolist(),msckf=int((d['msckf_points']>0).sum()),max_speed=float(np.sqrt(sum(d[k]**2 for k in ['vx','vy','vz'])).max()))
 print(json.dumps(result),flush=True)
(root/'DYNAMIC_FINISHED').touch()
