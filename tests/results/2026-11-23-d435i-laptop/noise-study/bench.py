from pathlib import Path
import shutil,re,subprocess, json,os,time
import numpy as np
top=Path.cwd(); ws=Path.home()/'sqrtvins_ws'; orig=ws/'profiles/d435i-947122071240'
runs=[('base',1,1),('a4',4,1),('a025',.25,1),('b4',1,4),('b025',1,.25),('a2',2,1),('a05',.5,1),('base_repeat',1,1)]
for key,a,b in runs:
 cfg=top/key;shutil.copytree(orig,cfg)
 f=cfg/'kalibr_imu_chain.yaml';s=f.read_text()
 for var,mult in [('accelerometer_noise_density',a),('accelerometer_random_walk',b)]:
  s,n=re.subn(r'(?m)^(\s*'+var+r':\s*)([0-9.eE+-]+)',lambda m:m[1]+str(float(m[2])*mult),s);assert n==1
 f.write_text(s)
 with (cfg/'out.log').open('w') as log:
  subprocess.run([top/'serial',cfg/'estimator_config.yaml',top/'laptop.bin',cfg/'trajectory.csv'],stdout=log,stderr=subprocess.STDOUT,check=True)
 r=np.genfromtxt(cfg/'trajectory.csv',names=True,delimiter=',')
 v=np.column_stack([r[x] for x in ('x','y','z')]);v-=v[0].copy();t=r['stamp_s']-r['stamp_s'][0]
 z=v[:,2];ok=np.isfinite(v).all(axis=1);failure=np.flatnonzero((abs(z)>.5)|(~ok))
 d=dict(label=key,noise_multiplier=a,walk_multiplier=b,n=len(v),finite=bool(ok.all()),max_abs_z=float(np.max(abs(z))) if ok.all() else None,last_z=float(z[-1]) if ok[-1] else None,xy_end=float(np.linalg.norm(v[-1,:2])) if ok[-1] else None,first_out_s=float(t[failure[0]]) if len(failure) else None,span_s=float(t[-1]),first_stamp=float(r['stamp_s'][0]),updates_mean=float(r['msckf_points'].mean()))
 with (top/'summaries.jsonl').open('a') as o:o.write(json.dumps(d)+'\n')
 print(d,flush=True)

