"""Test wide-baseline visual pose transfer across 247–249 s with bidirectional stereo-PnP."""
from pathlib import Path
import json
import zipfile
import sys

import cv2
import numpy as np
from scipy.spatial.transform import Rotation


root=Path(__file__).resolve().parent
origin=1795437180.4685376
K=np.array([[384.845703125,0,315.533721924],[0,384.845703125,242.486587524],[0,0,1]],float)
baseline=.05033440515399
cv2.setNumThreads(2);cv2.setRNGSeed(42)
sift=cv2.SIFT_create(nfeatures=1900,contrastThreshold=.012)
matcher=cv2.BFMatcher(cv2.NORM_L2)
prefix=sys.argv[1] if len(sys.argv)>1 else "event"
archive=zipfile.ZipFile(root/(prefix+".zip"))
all_t=np.array(sorted(float(k.split("-")[0]) for k in archive.namelist() if k.endswith("-L.jpg")))
def closest(t):
    return all_t[np.abs(all_t-origin-t).argmin()]


def prepare(stamp):
    frames=[cv2.imdecode(np.frombuffer(archive.read(f"{stamp:.6f}-{s}.jpg"),np.uint8),cv2.IMREAD_GRAYSCALE) for s in ("L","R")]
    left,right=frames
    keypoints,desc=sift.detectAndCompute(left,None)
    uv=np.float32([k.pt for k in keypoints]).reshape(-1,1,2)
    if len(uv)<12:
        return left,np.empty((0,2)),np.empty((0,128),np.float32),np.empty((0,3))
    flow=dict(winSize=(21,21),maxLevel=3,criteria=(3,25,.01))
    other,oa,_=cv2.calcOpticalFlowPyrLK(left,right,uv,None,**flow)
    back,ob,_=cv2.calcOpticalFlowPyrLK(right,left,other,None,**flow)
    uv=uv.reshape(-1,2);other=other.reshape(-1,2);back=back.reshape(-1,2)
    disparity=uv[:,0]-other[:,0]
    ok=(oa.ravel()>0)&(ob.ravel()>0)&(np.linalg.norm(uv-back,axis=1)<.5)&(abs(uv[:,1]-other[:,1])<.55)
    # Only the background has depth in this range. Most of the hand/table
    # foreground is substantially nearer to the camera.
    ok&=(disparity>1.5)&(disparity<K[0,0]*baseline/1.15)
    depth=K[0,0]*baseline/disparity[ok,None]
    xyz=np.column_stack(((uv[ok]-K[:2,2])/K[0,0]*depth,depth)).astype(np.float64)
    return left,uv[ok],np.ascontiguousarray(desc[ok]),xyz


def match(d1,d2):
    if min(len(d1),len(d2))<12:
        return np.empty((0,2),int)
    aa=matcher.knnMatch(d1,d2,k=2);bb=matcher.knnMatch(d2,d1,k=2)
    inverse={(m.trainIdx,m.queryIdx) for m,n in bb if m.distance<.74*n.distance}
    return np.array([(m.queryIdx,m.trainIdx) for m,n in aa if m.distance<.74*n.distance and (m.queryIdx,m.trainIdx) in inverse],dtype=int).reshape(-1,2)


def pnp(xyz,tgt):
    ok,rv,tv,inl=cv2.solvePnPRansac(xyz,tgt,K,None,iterationsCount=700,reprojectionError=1.9,confidence=.999,flags=cv2.SOLVEPNP_EPNP)
    if not ok or inl is None or len(inl)<9:
        return None
    idx=inl.ravel()
    rv,tv=cv2.solvePnPRefineLM(xyz[idx],tgt[idx],K,None,rv,tv)
    T=np.eye(4);T[:3,:3]=cv2.Rodrigues(rv)[0];T[:3,3]=tv.ravel()
    return T,idx,np.linalg.norm(cv2.projectPoints(xyz,rv,tv,K,None)[0].reshape(-1,2)-tgt,axis=1)


before=np.unique([closest(t) for t in [240.2,241.5,242.5,243.,243.5,244.,244.25,244.6,245.1,245.4,245.8,246.2,246.5,246.75,247.]])
after=np.unique([closest(t) for t in [249.1,249.45,249.75,250.,250.5,250.8,251.15,251.5,251.9,252.3,252.7,253.2,254.,255.2,256.5]])
if prefix=="event":
    jobs={a:after for a in before}
else:
    by_stamp={round(t*1000):t for t in all_t}
    jobs={}
    for a,b in json.loads((root/(prefix+"-requests.json")).read_text()):
        if round(a*1000) in by_stamp and round(b*1000) in by_stamp:
            jobs.setdefault(by_stamp[round(a*1000)],set()).add(by_stamp[round(b*1000)])
images={t:prepare(t) for t in sorted(set(jobs).union(*(set(l) for l in jobs.values())))}
accepted=[];trials=[]
for ta in jobs:
    ga,ua,da,xa=images[ta]
    for tb in sorted(jobs[ta]):
        gb,ub,db,xb=images[tb]
        m=match(da,db)
        if len(m)<12:
            continue
        ia,ib=m.T
        A=pnp(xa[ia],ub[ib]);B=pnp(xb[ib],ua[ia])
        if A is None or B is None:
            continue
        Tba,_,ea=A;Tab,_,eb=B
        accepted_idx=(ea<1.9)&(eb<1.9)
        good=int(accepted_idx.sum())
        if good<6:
            continue
        ua_ok=ua[ia[accepted_idx]];ub_ok=ub[ib[accepted_idx]]
        # Count distinct pixel locations, not multiple SIFT orientations at one location.
        count_unique=len(np.unique(np.rint(ua_ok/3),axis=0))
        area_px=min(cv2.contourArea(cv2.convexHull(ua_ok)),cv2.contourArea(cv2.convexHull(ub_ok)))
        cycle=Tba@Tab
        re=float(np.degrees(Rotation.from_matrix(cycle[:3,:3]).magnitude()))
        te=float(np.linalg.norm(cycle[:3,3]))
        sr=float(np.median(np.r_[ea[accepted_idx],eb[accepted_idx]]))
        trial=dict(t_a_s=ta-origin,t_b_s=tb-origin,n_matches=len(m),joint_inliers=good,unique_locations=count_unique,
                   min_area_fraction=float(area_px/307200),median_reprojection_px=sr,
                   reciprocal_translation_error_m=te,reciprocal_rotation_error_deg=re)
        trials.append(trial)
        if count_unique<(12 if prefix=="event" else 18) or good<.45*len(m) or area_px<.045*307200 or re>2.0 or te>.16 or sr>1.25:
            continue
        inv=np.linalg.inv(Tba)
        p=.5*(inv[:3,3]+Tab[:3,3])
        R=Rotation.from_matrix(np.stack([inv[:3,:3],Tab[:3,:3]])).mean().as_matrix()
        trial.update(T_a_b_rotation=R.tolist(),T_a_b_translation_m=p.tolist(),
                     stamp_a_s=float(ta),stamp_b_s=float(tb))
        accepted.append((trial,ua_ok,ub_ok))

accepted.sort(key=lambda k:-k[0]["unique_locations"])
(root/(prefix+"-trials.json")).write_text(json.dumps(trials,indent=2),encoding="utf8")
(root/(prefix+"-validated.json")).write_text(json.dumps([k[0] for k in accepted],indent=2),encoding="utf8")
if accepted:
    # Show the most informative match spanning at least 5 s; resort to the
    # strongest overlap if none pass the metric tests at that time difference.
    pool=[v for v in accepted if v[0]["t_b_s"]-v[0]["t_a_s"]>=5.]
    d,u,v=(pool or accepted)[0]
    g1=images[d["stamp_a_s"]][0];g2=images[d["stamp_b_s"]][0]
    canvas=cv2.cvtColor(np.hstack([g1,g2]),cv2.COLOR_GRAY2BGR)
    for p,q in zip(u[::max(1,len(u)//60)],v[::max(1,len(u)//60)]):
        i=tuple(np.rint(p).astype(int));j=tuple((np.rint(q)+[640,0]).astype(int))
        cv2.line(canvas,i,j,(80,210,255),1,cv2.LINE_AA)
        cv2.circle(canvas,i,3,(50,240,70),-1);cv2.circle(canvas,j,3,(50,240,70),-1)
    cv2.putText(canvas,f"{d['t_a_s']:.2f}s  /  {d['t_b_s']:.2f}s     {d['unique_locations']} distinct points", (12,28),0,.8,(255,255,255),2)
    cv2.imwrite(str(root/(prefix+"-match.jpg")),canvas)
print("trials",len(trials),"validated",len(accepted))
for d,_,_ in accepted[:7]:
    print(d["t_a_s"],d["t_b_s"],d["unique_locations"],d["median_reprojection_px"],d["T_a_b_translation_m"])
