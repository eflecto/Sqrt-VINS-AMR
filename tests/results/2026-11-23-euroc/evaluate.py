"""Post-process recorded positions and the first linear step. GT never enters replay."""
import csv, json
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parent
modes=('baseline','qr')
def load_points(path):
    times=[];points=[]
    with path.open() as f:
        for row in csv.reader(f):
            if not row or row[0].startswith(('#','sensor_ns')):continue
            times.append(int(row[0]));points.append([float(v) for v in row[1:4]])
    t=np.array(times,dtype=np.int64)
    assert np.all(t[1:]>t[:-1]),path
    return t,np.asarray(points).reshape(-1,3)
def gt_at(t,gt,p):
    hi=np.searchsorted(gt,t)
    j=np.minimum(hi,len(gt)-1);i=np.maximum(j-1,0)
    ok=(t>=gt[0])&(t<=gt[-1])&((gt[j]-gt[i]<=20_000_000)|(gt[j]==t))
    w=(t-gt[i])/np.maximum(gt[j]-gt[i],1)
    return ok,p[i]+(p[j]-p[i])*w[:,None]
def yaw_fit(p,ref):
    a,b=p-p.mean(0),ref-ref.mean(0)
    theta=np.arctan2(np.sum(a[:,0]*b[:,1]-a[:,1]*b[:,0]),np.sum(a[:,:2]*b[:,:2]))
    c,s=np.cos(theta),np.sin(theta)
    r=np.array([[c,s,0],[-s,c,0],[0,0,1]])
    return a@r+ref.mean(0),float(theta)
def rmse(a):
    return float(np.sqrt(np.mean(np.sum(a*a,axis=1))))
def audit(ds,baseline,qr):
    def read(p,name):return np.loadtxt(p/(name+'.txt')).astype(np.float32)
    if not (baseline/'H.txt').exists():return None
    h,u,r=[read(baseline,n) for n in ('H','U','r')]
    f64=np.float64
    n=len(r);a=h.astype(f64)@u.astype(f64).T
    b=np.vstack((a,np.eye(n)));d=np.r_[r,np.zeros(n)]
    x=u.astype(f64).T@np.linalg.lstsq(b,d,rcond=None)[0]
    def error(v):return float(np.linalg.norm(v.astype(f64)-x)/np.linalg.norm(x))
    s_saved=read(baseline,'S').astype(f64)
    ev=np.linalg.eigvalsh(s_saved)
    identical=(qr/'H.txt').exists() and all(np.array_equal(read(baseline,k),read(qr,k)) for k in ('H','U','r'))
    out=dict(n=n,rank=int(np.linalg.matrix_rank(b)),cond_aug=float(np.linalg.cond(b)),
             min_eig_stored_S=float(ev[0]),nonpositive_eig_stored_S=int(np.sum(ev<=0)),
             eigen_llt_info=int((baseline/'llt_info.txt').read_text()),
             identical_first_inputs=bool(identical),native_llt32_rel=error(read(baseline,'dx')),
             native_qr64_rel=error(read(qr,'dx')) if identical else None)
    for dtype in [np.float32,np.float64]:
        tag=str(np.dtype(dtype));hp,up,rp=h.astype(dtype),u.astype(dtype),r.astype(dtype)
        ap=hp@up.T; sys=np.vstack((ap,np.eye(n,dtype=dtype)))
        q,rr=np.linalg.qr(sys,mode='reduced')
        dx=up.T@np.linalg.solve(rr,q.T@d.astype(dtype))
        out['offline_qr_'+tag+'_rel']=error(dx)
        try:
            m=np.eye(n,dtype=dtype)+ap@ap.T
            L=np.linalg.cholesky(m)
            w=np.linalg.solve(L.T,np.linalg.solve(L,rp))
            out['offline_llt_'+tag+'_rel']=error(up.T@(ap.T@w))
        except np.linalg.LinAlgError:out['offline_llt_'+tag+'_rel']=None
    return out
def evaluate(seq):
    paths={m:root/'runs'/(seq+'-'+m) for m in modes}
    data={};positions={};result={}
    for mode,d in paths.items():
        code=int((d/'exit.txt').read_text());entry={'exit':code}
        if (d/'poses.csv').exists():
            data[mode],positions[mode]=load_points(d/'poses.csv')
        if (d/'coverage.txt').exists():
            start,end,processed,count,total=map(int,(d/'coverage.txt').read_text().split())
            entry.update(input_frames=total,processed=processed,poses=count,source_span_s=(end-start)*1e-9)
            if len(data[mode]):
                t=data[mode]
                entry.update(first_pose_s=(t[0]-start)*1e-9,pose_span_s=(t[-1]-t[0])*1e-9)
                if (d/'init_frame_ns.txt').exists():
                    entry['init_latency_data_s']=(int((d/'init_frame_ns.txt').read_text())-start)*1e-9
        entry['step_calls']=len((d/'calls.txt').read_text().splitlines()) if (d/'calls.txt').exists() else 0
        result[mode]=entry
    result['audit']=audit(seq,paths['baseline'],paths['qr'])
    if len(data)!=2:return result
    t,i,j=np.intersect1d(data['baseline'],data['qr'],return_indices=True)
    refs=list((root/'datasets'/seq).rglob('state_groundtruth_estimate0/data.csv'));assert len(refs)==1
    mav=refs[0].parents[1]
    def stamps(file):
        with file.open() as f:
            return np.array([int(row[0]) for row in csv.reader(f) if row and not row[0].startswith('#')],dtype=np.int64)
    cam=np.intersect1d(stamps(mav/'cam0/data.csv'),stamps(mav/'cam1/data.csv'))
    samples=stamps(mav/'imu0/data.csv')
    eligible=cam[(cam>=samples[0])&(cam<samples[-1])]
    result['stereo_frames_with_exact_imu_sample']=int(np.isin(eligible,samples).sum())
    result['frames_with_strict_imu_bracket']=int(len(eligible))
    if all(result[m]['exit']==0 for m in modes):
        assert all(result[m]['processed']==len(eligible) for m in modes)
    gt,p=load_points(refs[0]);valid,ref=gt_at(t,gt,p)
    t,ref=t[valid],ref[valid]
    result.update(common_with_reference=len(t))
    if len(t)<3:return result
    # Nearest common timestamp to t+1 s, tolerance 2 ms; no extrapolation.
    wanted=t+1_000_000_000
    b=np.minimum(np.searchsorted(t,wanted),len(t)-1)
    a=np.maximum(b-1,0)
    end=np.where(abs(t[b]-wanted)<abs(t[a]-wanted),b,a)
    start=np.flatnonzero(abs(t[end]-wanted)<=2_000_000)
    end=end[start];result['relative_pairs']=len(start)
    for mode,idx in zip(modes,[i,j]):
        fit,theta=yaw_fit(positions[mode][idx][valid],ref)
        diff=fit-ref
        result[mode].update(ate_m=rmse(diff),increment_1s_rmse_m=rmse(diff[end]-diff[start]) if len(start) else None,
                            yaw_alignment_rad=theta)
    return result
if __name__=='__main__':
    rows={s:evaluate(s) for s in ['V1_01_easy','V1_02_medium','V1_03_difficult']}
    (root/'results.json').write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    print(json.dumps(rows,indent=2))

