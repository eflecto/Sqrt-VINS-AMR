from pathlib import Path
import json,os,re,subprocess,sys,time,datetime,sqlite3,signal
import numpy as np
root=Path(__file__).resolve().parents[1]
ws=Path.home()/'sqrtvins_ws'
names=['133156-993227','133234-608180','152800-358152','153258-554030','154128-020646']
env=dict(os.environ,ROS_DOMAIN_ID='87',OPENBLAS_NUM_THREADS='1')
def wait_for(path):
 while not path.exists():time.sleep(3)
def save(path,obj):
 tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n');tmp.replace(path)
def run(stem):
 src=root/'originals'/(stem+'.db3')
 wait_for(src.with_suffix('.db3.verified'))
 d=root/'results'/stem;d.mkdir(exist_ok=True)
 if (d/'result.json').exists():return
 wait_for(d/'clock.json')
 clock=json.loads((d/'clock.json').read_text());t0=time.monotonic()
 if stem.endswith('133234-608180'):
  bag=ws/'laptop-20261123-133234/vio-mcap-backend-m14'
 else:
  bag=d/'stereo-imu'
  if not (d/'conversion.json').is_file():
   if bag.exists():raise RuntimeError('incomplete conversion '+str(bag))
   with (d/'conversion.log').open('w') as log:
    subprocess.run([sys.executable,str(root/'tools'/ 'convert.py'),str(src),str(bag),str(clock['offset_ms'])],stdout=log,stderr=subprocess.STDOUT,check=True)
   assert (d/'conversion.json').is_file()
 assert (bag/'metadata.yaml').is_file()
 print('replay',stem,flush=True)
 with (d/'watch.log').open('w') as out:
  observer=subprocess.Popen([sys.executable,str(root/'tools'/'watch.py')],env=env,cwd=d,stdout=out,stderr=subprocess.STDOUT)
  try:
   for i in range(100):
    if (d/'watch-ready').exists():break
    if observer.poll() is not None:raise RuntimeError('observer exited')
    time.sleep(.1)
   assert (d/'watch-ready').exists()
   with (d/'replay.log').open('w') as log:
    launch=subprocess.run(['bash',str(ws/'checks/start_sqrtvins_bench.sh'),'--bag',str(bag)],env=env,stdout=log,stderr=subprocess.STDOUT)
   time.sleep(.4)
  finally:
   observer.terminate();observer.wait(timeout=20)
 if launch.returncode: raise RuntimeError('replay failed '+str(d))
 with sqlite3.connect(src.as_uri()+'?mode=ro',uri=True) as db:
  source_span=db.execute('SELECT (max(timestamp)-min(timestamp))*1e-9 FROM messages').fetchone()[0]
 r=np.atleast_1d(np.genfromtxt(d/'trajectory.csv',names=True,delimiter=',',dtype=None,encoding='utf-8'))
 lines=(d/'replay.log').read_text();logdir=Path(re.search(r'^Logs: (.+)$',lines,re.M)[1])
 result=dict(stem=stem,source_db3=str(src),bag=str(bag),logdir=str(logdir),clock=clock,n=len(r),source_span_s=source_span,wall_s=time.monotonic()-t0)
 if len(r):
  p=np.column_stack([r[n] for n in ('x_m','y_m','z_m')]);t=(r['stamp_ns']-r['stamp_ns'][0])*1e-9;q=np.stack([r[n] for n in ['qx','qy','qz','qw']],axis=1)
  good=bool(np.isfinite(p).all() and np.isfinite(q).all());result.update(finite=good,monotonic=bool((np.diff(t)>0).all()),span_s=float(t[-1]))
  if good:
   p-=p[0].copy();step=np.linalg.norm(np.diff(p,axis=0),axis=1)
   result.update(end_m=p[-1].tolist(),end_distance_m=float(np.linalg.norm(p[-1])),max_abs_xyz_m=np.abs(p).max(axis=0).tolist(),path_length_m=step.sum().item(),max_step_m=float(step.max()) if len(step) else 0,pose_rate_hz=(len(t)-1)/float(t[-1]) if t[-1]>0 else 0,qnorm_range=[float(np.linalg.norm(q,axis=1).min()),float(np.linalg.norm(q,axis=1).max())])
   if len(t)>1:result['max_output_gap_s']=np.diff(t).max().item()
 save(d/'result.json',result);print('done',stem,result['n'],flush=True)
for name in names:
 stem='d435i-20261123-'+name
 try:run(stem)
 except Exception as e:
  d=root/'results'/stem;d.mkdir(exist_ok=True);(d/'error.txt').write_text(repr(e));print('error',stem,repr(e),flush=True)
print('batch complete',flush=True)
