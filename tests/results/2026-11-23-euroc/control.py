"""Diagnostic on V1_02 only. Same reader, fixed calibration and window, stock library and static initializer."""
import os, shutil, subprocess
from pathlib import Path
root=Path(__file__).resolve().parent
workspace=Path.home()/'sqrtvins_ws'
out=root/'control-static-medium';out.mkdir()
config=out/'config';shutil.copytree(root/'config',config)
file=config/'estimator_config.yaml'
old=file.read_text();assert old.count('init_dyn_use: true')==1
file.write_text(old.replace('init_dyn_use: true','init_dyn_use: false'))
lib=workspace/'build/ov_srvins'
env=dict(os.environ,EUROC_SOLVER='baseline',LD_LIBRARY_PATH=str(lib)+':'+os.environ.get('LD_LIBRARY_PATH',''),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
linked=subprocess.check_output(['ldd',root/'replay'],env=env,text=True)
assert str(lib/'libov_srvins_lib.so') in linked
(out/'linked.txt').write_text(linked)
dataset=root/'datasets/V1_02_medium/mav0'
with (out/'log.txt').open('w') as log:
    p=subprocess.run([root/'replay',file,dataset],env=env,cwd=out,stdout=log,stderr=subprocess.STDOUT)
(out/'exit.txt').write_text(str(p.returncode)+'\n')
if p.returncode==0:
    from evaluate import load_points,gt_at,yaw_fit,rmse
    t,pts=load_points(out/'poses.csv');gt,ref=load_points(dataset/'state_groundtruth_estimate0/data.csv')
    valid,ref=gt_at(t,gt,ref);fit,_=yaw_fit(pts[valid],ref[valid])
    (out/'score.txt').write_text(f'{sum(valid)} {rmse(fit-ref[valid]):.12g}\n')

