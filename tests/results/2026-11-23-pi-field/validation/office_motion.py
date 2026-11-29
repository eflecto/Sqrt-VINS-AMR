"""Check how often the background aligns to a single office reference at 1 Hz."""
import csv,json,sys,zipfile
from pathlib import Path

import cv2
import numpy as np

cv2.setNumThreads(2)
cv2.setRNGSeed(42)
source,out=map(Path,sys.argv[1:3])
with zipfile.ZipFile(source) as z,out.open("w",newline="") as stream:
    index=json.loads(z.read("index.json"))
    ids=sorted(map(int,index));stamp=np.array([int(index[str(k)]) for k in ids])*1.e-9
    t=stamp-stamp[0]
    ref=min(range(len(ids)),key=lambda i:abs(t[i]-600))
    def read(i):
        img=cv2.imdecode(np.frombuffer(z.read(f"{ids[i]}.jpg"),np.uint8),0)
        return cv2.resize(img,(320,240),interpolation=cv2.INTER_AREA)
    reference=read(ref)
    mask=np.zeros_like(reference);mask[8:195,8:312]=255
    uv=cv2.goodFeaturesToTrack(reference,280,.01,5,mask=mask)
    writer=csv.writer(stream)
    writer.writerow(["stamp_s","s_from_first_left","inliers","cells","warped_background_shift_px","accepted"])
    for i in np.flatnonzero(t>=350):
        cur=read(i); lk=dict(winSize=(15,15),maxLevel=3,criteria=(3,20,.02))
        v,sa,_=cv2.calcOpticalFlowPyrLK(reference,cur,uv,None,**lk)
        back,sb,_=cv2.calcOpticalFlowPyrLK(cur,reference,v,None,**lk)
        good=(sa.ravel()>0)&(sb.ravel()>0)&(np.linalg.norm(uv[:,0]-back[:,0],axis=1)<.7)
        a,b=uv[good,0],v[good,0]
        if len(a)<12:
            writer.writerow([stamp[i],t[i],0,0,"",False]);continue
        H,flags=cv2.findHomography(a,b,cv2.RANSAC,1.2)
        if H is None:
            writer.writerow([stamp[i],t[i],0,0,"",False]);continue
        a=a[flags.ravel()>0];cells=len(np.unique((a//[40,40]).astype(int),axis=0))
        grid=np.array([[[55,40]],[[160,40]],[[265,40]],[[55,110]],[[160,110]],[[265,110]],[[55,180]],[[160,180]],[[265,180]]],np.float32)
        displacement=2*np.linalg.norm(cv2.perspectiveTransform(grid,H)-grid,axis=2)
        writer.writerow([stamp[i],t[i],len(a),cells,float(np.median(displacement)),bool(len(a)>=24 and cells>=8)])
