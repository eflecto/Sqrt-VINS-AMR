"""Check cumulative stereo odometry against direct PnP from one static reference frame."""
import csv
import json
from pathlib import Path
import sqlite3
import struct
import sys

import cv2
import numpy as np


bag=Path(sys.argv[1]).resolve()
root=Path(__file__).resolve().parent
d=sqlite3.connect(bag.as_uri()+"?mode=ro",uri=True)
topics=dict(d.execute("select name,id from topics"))
ids={}
for side in ("Infrared_1","Infrared_2"):
    key=next(k for k in topics if "/"+side+"/image/data" in k)
    ids[side]=np.array(list(d.execute("select id,timestamp from messages where topic_id=? order by id",(topics[key],))))
def image(side,idx):
    raw,=d.execute("select data from messages where id=?",(int(ids[side][idx,0]),)).fetchone()
    return np.frombuffer(raw[-307200:],np.uint8).reshape(480,640)
def nearest(t):
    return np.abs(ids["Infrared_1"][:,1]/1e9-t).argmin()


sift=cv2.SIFT_create(nfeatures=2500,contrastThreshold=.012)
cv2.setNumThreads(2)
cv2.setRNGSeed(42)
matcher=cv2.BFMatcher(cv2.NORM_L2)
f=384.845703125
pp=np.array([315.533721924,242.486587524])
K=np.array([[f,0.,pp[0]],[0.,f,pp[1]],[0,0,1.]])
b=.05033440515399
accel_key=next(k for k in topics if "/Accel_0/imu/data" in k)
accel=np.array([[t*1.e-9,*struct.unpack_from("<3d",buf,228)] for t,buf in d.execute(
    "select timestamp,data from messages where topic_id=? order by id",(topics[accel_key],))])
def local_level(t):
    up=accel[np.abs(accel[:,0]-t)<.6,1:].mean(axis=0)
    up/=np.linalg.norm(up)
    forward=np.array([0.,0.,1.])-up*up[2]
    forward/=np.linalg.norm(forward)
    return np.stack([forward,np.cross(up,forward),up])


def features(idx):
    left=image("Infrared_1",idx)
    key,desc=sift.detectAndCompute(left,None)
    return left,np.float32([k.pt for k in key]),desc


def anchor(idx):
    left,uv,desc=features(idx)
    right=image("Infrared_2",idx)
    pts=uv.reshape(-1,1,2)
    opts=dict(winSize=(21,21),maxLevel=3,criteria=(3,20,.01))
    other,s1,_=cv2.calcOpticalFlowPyrLK(left,right,pts,None,**opts)
    back,s2,_=cv2.calcOpticalFlowPyrLK(right,left,other,None,**opts)
    other=other.reshape(-1,2);back=back.reshape(-1,2)
    disparity=uv[:,0]-other[:,0]
    ok=(s1.ravel()>0)&(s2.ravel()>0)&(np.linalg.norm(uv-back,axis=1)<.6)&(abs(uv[:,1]-other[:,1])<.65)&(disparity>2.25)&(disparity<120)
    depth=f*b/disparity[ok,None]
    xyz=np.column_stack(((uv[ok]-pp)/f*depth,depth)).astype(np.float64)
    return xyz,desc[ok]


refs=[(float(t),*anchor(nearest(t)),local_level(t)) for t in (2.,55.,68.)]
rows=[]
for t in list(np.arange(2,57,3))+list(np.arange(57,69.99,.25)):
    idx=nearest(t)
    _,uv,ds=features(idx)
    for at,xyz,ref_ds,level_from_camera in refs:
        matches=matcher.knnMatch(ref_ds,ds,k=2)
        pairs=sorted([(m.distance,m.queryIdx,m.trainIdx) for m,n in matches if m.distance<.72*n.distance])
        used=set();ix=[];iy=[]
        for _,i,j in pairs:
            if j not in used:
                ix.append(i);iy.append(j);used.add(j)
        if len(ix)<8:
            continue
        obj,im=xyz[ix],uv[iy]
        ok,rv,tv,ins=cv2.solvePnPRansac(obj,im,K,None,iterationsCount=2000,reprojectionError=2.,confidence=.999,
                                       flags=cv2.SOLVEPNP_EPNP)
        if not ok or len(ins)<10:
            continue
        ins=ins.ravel()
        rv,tv=cv2.solvePnPRefineLM(obj[ins],im[ins],K,None,rv,tv)
        R=cv2.Rodrigues(rv)[0]
        pos=-(R.T@tv.ravel())
        reproject=cv2.projectPoints(obj[ins],rv,tv,K,None)[0].reshape(-1,2)
        err=np.linalg.norm(reproject-im[ins],axis=1)
        rows.append([ids["Infrared_1"][idx,1]/1.e9,at,len(ins),len(ix),float(np.median(err)),*pos, *(level_from_camera@pos)])
out=root/(bag.stem+"-anchor-stereo.csv")
with out.open("w",encoding="utf-8",newline="") as s:
    w=csv.writer(s)
    w.writerow("target_recorder_s,reference_recorder_s,inliers,descriptor_matches,median_reprojection_px,x_ref_cam_m,y_ref_cam_m,z_ref_cam_m,forward_ref_m,left_ref_m,up_ref_m".split(","))
    w.writerows(rows)
print(len(rows),out)
