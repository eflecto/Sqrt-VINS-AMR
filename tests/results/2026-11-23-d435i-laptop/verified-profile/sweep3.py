from pathlib import Path
import sys, re, shutil, json, os, subprocess
import numpy as np
root=Path.cwd()
lab=root.parent/'noise-study-pJWJ'
base=Path(os.environ.get('SQRTVINS_SWEEP_BASE', root/'original-profile'))
cases=json.load(open(sys.argv[1]))
for name,cfg in cases.items():
    folder=root/name
    folder.mkdir(exist_ok=True)
    for original in base.glob('*.yaml'):
        txt=original.read_text()
        for key,val in cfg.items():
            if key.startswith('_'): continue
            pattern=r'(?m)^(\s*'+key+r':\s*)([^#\n]+)'
            if re.search(pattern, txt):
                txt=re.sub(pattern,lambda m:m[1]+str(val)+' ',txt)
            elif original.name=='estimator_config.yaml' and key.startswith('fi_'):
                txt+='\n'+key+': '+str(val)+'\n'
        (folder/original.name).write_text(txt)
    argv=[str(lab/'serial'),str(folder/'estimator_config.yaml'),str(root/cfg.get('_input',str(lab/'laptop.bin'))),str(folder/'traj.csv')]
    with (folder/'log').open('w') as out:
        res=subprocess.run(argv,stdout=out,stderr=subprocess.STDOUT,env=os.environ)
    if not (folder/'traj.csv').is_file(): print(name,res.returncode,flush=True);continue
    r=np.atleast_1d(np.genfromtxt(folder/'traj.csv',names=True,delimiter=','));n=len(r)
    result={'name':name,'n':n,'exit':res.returncode}
    if n:
        p=np.column_stack([r[k] for k in 'xyz']); p-=p[0].copy();t=r['stamp_s']
        result.update(t0=t[0],secs=t[-1]-t[0],max=np.max(np.abs(p),axis=0).tolist(),end=p[-1].tolist(),pts=int(np.sum(r['msckf_points'])),nonempty=int(np.sum(r['msckf_points']>0)))
    print(json.dumps(result),flush=True)

