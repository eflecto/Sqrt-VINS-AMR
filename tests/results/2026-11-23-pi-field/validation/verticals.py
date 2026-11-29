"""Use long vertical building edges to check gravity direction on selected views."""
import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
from check import K,quat


def estimate(im):
    lsd=cv2.createLineSegmentDetector(cv2.LSD_REFINE_STD)
    segments=lsd.detect(im)[0]
    if segments is None:return None
    lines=np.asarray(segments).reshape(-1,2,2)
    d=lines[:,1]-lines[:,0];length=np.linalg.norm(d,axis=1)
    use=(length>22)&(abs(d[:,1])>2.9*abs(d[:,0]))&(lines.mean(axis=1)[:,1]<385)
    lines=lines[use];length=length[use]
    if len(lines)<8:return None
    rays=np.concatenate((lines,np.ones((*lines.shape[:2],1))),axis=2)@np.linalg.inv(K).T
    norms=np.cross(rays[:,0],rays[:,1]);norms/=np.linalg.norm(norms,axis=1)[:,None]
    w=np.minimum(length,100)/100
    rng=np.random.default_rng(42)
    def mode(norms,w):
        if len(norms)<4:return None
        i,j=rng.integers(len(norms),size=(2,800))
        vs=np.cross(norms[i],norms[j])
        vs/=np.maximum(1.e-9,np.linalg.norm(vs,axis=1))[:,None]
        ok=abs(vs[:,1])>.75
        if not ok.any():return None
        vs=vs[ok]
        residual=np.abs(norms@vs.T); wght=np.maximum(0,1-(residual/np.sin(np.deg2rad(1.2)))**2)
        v=vs[np.argmax(w@wght)]
        for _ in range(3):
            r=abs(norms@v);keep=r<np.sin(np.deg2rad(1.8))
            if keep.sum()<4:return None
            v=np.linalg.svd(norms[keep]*np.sqrt(w[keep])[:,None],full_matrices=False)[2][-1]
        return -v if v[1]>0 else v,keep
    res=mode(norms,w)
    if res is None:return None
    up,keep=res
    pts=lines[keep].mean(axis=1)
    copies=[]
    for _ in range(24):
        ii=rng.choice(len(norms),len(norms),replace=True);other=mode(norms[ii],w[ii])
        if other is not None:copies.append(np.degrees(np.arccos(np.clip(other[0]@up,-1,1))))
    return dict(up_cam=up.tolist(),lines=int(keep.sum()),span_x_px=float(np.ptp(pts[:,0])),
                line_direction_bootstrap_p90_deg=float(np.quantile(copies,.90)) if copies else None)


def main():
    poses,images,output=map(Path,sys.argv[1:4])
    a=np.genfromtxt(poses,delimiter=",",names=True,invalid_raise=False)
    out=[]
    with zipfile.ZipFile(images) as z:
        frames=json.loads(z.read("frames.json"))
        for row in frames.values():
            if "stamp" not in row:continue
            stamp=row["stamp"];t=stamp*1.e-9
            img=cv2.imdecode(np.frombuffer(z.read(f"{stamp}_0.png"),np.uint8),0)
            res=estimate(img)
            if not res:continue
            res["stamp_s"]=t
            k=np.argmin(abs(a["stamp_s"]-t))
            if abs(a["stamp_s"][k]-t)<.04:
                g=quat(a[k]).inv().apply([0.,0.,1.])
                res["structural_vs_vio_deg"]=float(np.rad2deg(np.arccos(np.clip(g@res["up_cam"],-1,1))))
            if row["imu"]:
                imu=np.array(row["imu"])[:,1:4]
                mean=imu.mean(axis=0)
                res["specific_force_rms_mss"]=float(np.sqrt(np.mean(np.sum((imu-mean)**2,axis=1))))
                res["structural_vs_accel_deg"]=float(np.rad2deg(np.arccos(np.clip(mean@res["up_cam"]/np.linalg.norm(mean),-1,1))))
            out.append(res)
    output.write_text(json.dumps(out,indent=2))
    for x in out:print(round(x["stamp_s"]-1795452653.589,2),x["lines"],round(x["span_x_px"]),round(x["line_direction_bootstrap_p90_deg"],2),x.get("structural_vs_vio_deg"),round(x.get("structural_vs_accel_deg",0),2))


if __name__=="__main__":
    main()
