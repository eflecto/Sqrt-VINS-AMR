from pathlib import Path
import shutil,subprocess,re,json,numpy as np
lab=Path.cwd(); ws=Path.home()/'sqrtvins_ws'
ref=ws/'src/sqrtVINS/config'
def series(tag,source,mods):
    folder=lab/tag;folder.mkdir(exist_ok=True)
    for n in ['kalibr_imu_chain.yaml','kalibr_imucam_chain.yaml']:shutil.copy2(lab/'selected4'/n, folder/n)
    txt=(ref/source).read_text()
    for k,v in mods.items():
        pat=rf'(?m)^({k}:\s*)([^#\n]+)'
        if re.search(pat,txt):txt=re.sub(pat,lambda m:m[1]+str(v)+' ',txt)
        else:txt+='\n'+k+': '+str(v)+'\n'
    cap=float(re.search(r'(?m)^track_frequency:\s*(\S+)',txt)[1]);dump=folder/'input.bin'
    script=(lab.parent/'noise-study-pJWJ/extract.py').read_text().replace('1/16','1/'+str(cap))
    (folder/'extract.py').write_text(script);p=subprocess.run(['python3',str(folder/'extract.py'),str(lab.parent/'vio-mcap-backend-m14'),str(dump)],capture_output=True)
    assert p.returncode==0,p.stderr
    (folder/'estimator_config.yaml').write_text(txt)
    with (folder/'log').open('w') as out:
        result=subprocess.run([str(lab.parent/'noise-study-pJWJ/serial'),str(folder/'estimator_config.yaml'),str(dump),str(folder/'traj.csv')],stdout=out,stderr=subprocess.STDOUT)
    row={'name':tag,'source':source,'cap':cap,'changes':mods,'exit':result.returncode,'extract':p.stdout.decode().strip()}
    tr=folder/'traj.csv'
    if tr.exists() and tr.stat().st_size>90:
        r=np.atleast_1d(np.genfromtxt(tr,names=True,delimiter=','));q=np.stack([r[k]-r[k][0] for k in 'xyz'],axis=1)
        row.update(n=len(r),span=float(r['stamp_s'][-1]-r['stamp_s'][0]),t0=float(r['stamp_s'][0]),finite=bool(np.isfinite(q).all()),max_abs=np.max(abs(q),axis=0).tolist(),end=q[-1].tolist())
    else:row['n']=0
    with open('upstream.jsonl','a') as out:print(json.dumps(row),file=out)
    print(row,flush=True)
series('upstream-euroc-stereo','euroc_mav/estimator_config.yaml',{})
series('upstream-rs-stereo','rs_d455/estimator_config.yaml',{'max_cameras':2,'use_imuavg':'true','use_rk4int':'true'})
