"""Direct stereo-PnP on eight original image pairs without chaining intermediate poses."""
from pathlib import Path
import json
import zipfile
import cv2
import numpy as np
from scipy.spatial.transform import Rotation

out=Path(__file__).resolve().parent
z=zipfile.ZipFile(out/"first-26s-frames.zip")
frame_keys=sorted(k[:-6] for k in z.namelist() if k.endswith("-1.raw"))
K=np.array([[384.845703125,0.,315.533721924],[0.,384.845703125,242.486587524],[0.,0.,1.]])
base=.05033440515399
sift=cv2.SIFT_create(nfeatures=1800,contrastThreshold=.008)
cv2.setNumThreads(2);cv2.setRNGSeed(42)
frames=[]
for key in frame_keys:
    left,right=[np.frombuffer(z.read(key+f"-{i}.raw"),np.uint8).reshape(480,640) for i in (1,2)]
    mask=np.zeros_like(left);mask[:330,:510]=255
    points,desc=sift.detectAndCompute(left,mask)
    uv=np.array([k.pt for k in points],dtype="float32").reshape(-1,1,2)
    lk=dict(winSize=(21,21),maxLevel=3, criteria=(3,20,.012))
    ir,a,_=cv2.calcOpticalFlowPyrLK(left,right,uv,None,**lk)
    back,b,_=cv2.calcOpticalFlowPyrLK(right,left,ir,None,**lk)
    uv=uv[:,0];ir=ir[:,0];back=back[:,0]
    disp=uv[:,0]-ir[:,0]
    ok=(a.ravel()>0)&(b.ravel()>0)&(np.linalg.norm(uv-back,axis=1)<.6)&(abs(uv[:,1]-ir[:,1])<.65)&(disp>1.75)&(disp<45)
    depth=(K[0,0]*base/disp[ok])[:,None]
    xyz=np.column_stack(((uv[ok]-K[:2,2])/K[0,0]*depth,depth))
    frames.append((float(key.split("-")[0])-1795437689.4342124,uv[ok],desc[ok],xyz))
def pose(xy,xyz):
    ok,rv,tv,inds=cv2.solvePnPRansac(xyz,xy,K,None,iterationsCount=600,reprojectionError=1.5,confidence=.999,flags=cv2.SOLVEPNP_EPNP)
    if not ok or len(inds)<8:
        return None
    ii=inds.ravel();rv,tv=cv2.solvePnPRefineLM(xyz[ii],xy[ii],K,None,rv,tv)
    T=np.eye(4);T[:3,3]=tv.ravel();T[:3,:3]=cv2.Rodrigues(rv)[0]
    err=np.linalg.norm(cv2.projectPoints(xyz,rv,tv,K,None)[0].reshape(-1,2)-xy,axis=1)
    return T,err
m=cv2.BFMatcher(cv2.NORM_L2)
results=[]
for ref in [0,1]:
    ta,u,d,x=frames[ref]
    for tb,v,e,y in frames[ref+1:]:
        a=m.knnMatch(d,e,k=2);b=m.knnMatch(e,d,k=2)
        reverse={(k.trainIdx,k.queryIdx) for k,n in b if k.distance<.72*n.distance}
        matches=[(k.queryIdx,k.trainIdx) for k,n in a if k.distance<.72*n.distance and (k.queryIdx,k.trainIdx) in reverse]
        if len(matches)<8:
            print(f"No direct estimate for {ta:.2f}-{tb:.2f} s, {len(matches)} mutual matches")
            continue
        ia,ib=np.array(matches).T
        A=pose(v[ib],x[ia]);B=pose(u[ia],y[ib])
        if A is None or B is None:
            continue
        F,ef=A;B,eb=B;good=(ef<1.5)&(eb<1.5)
        fwd=np.linalg.inv(F)
        pp=.5*(fwd[:3,3]+B[:3,3])
        results.append(dict(start_s=ta,end_s=tb,n_mutual_matches=len(ia),n_joint_inliers=int(good.sum()),
                            n_distinct_locations=int(len(np.unique(np.rint(u[ia[good]]/3),axis=0))),
                            median_reprojection_px=float(np.median(np.r_[ef[good],eb[good]])),
                            estimated_displacement_m=float(np.linalg.norm(pp)),translation_m=pp.tolist(),
                            reciprocal_translation_disagreement_m=float(np.linalg.norm(fwd[:3,3]-B[:3,3])),
                            estimated_rotation_deg=np.degrees(Rotation.from_matrix(fwd[:3,:3]).magnitude()).item()))
(out/"first-26s-direct.json").write_text(json.dumps(results,indent=2),encoding="utf8")
for v in results: print(v["start_s"],v["end_s"],v["n_distinct_locations"],round(v["estimated_displacement_m"],5),round(v["reciprocal_translation_disagreement_m"],5))
