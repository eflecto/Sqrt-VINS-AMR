"""Compare a ROS VIO run to direct metric stereo-PnP observations relative to 55 s."""
import argparse
import json
from pathlib import Path
import sqlite3
import struct

import numpy as np
from scipy.spatial.transform import Rotation, Slerp


parser=argparse.ArgumentParser()
parser.add_argument("bag",type=Path)
parser.add_argument("trajectory",type=Path)
parser.add_argument("--clock",choices=["backend","sdk"],required=True)
args=parser.parse_args()
root=Path(__file__).resolve().parent
db=sqlite3.connect(args.bag.resolve().as_uri()+"?mode=ro",uri=True)
records=[]
for ts,blob in db.execute("select timestamp,data from messages where topic_id=(select id from topics where name like '%/Infrared_1/image/metadata') order by id"):
    meta=dict(k.split("=",1) for k in blob[8:].strip(b"\0").decode().split(";") if "=" in k)
    stamp=(int(meta["Backend Timestamp"])-14)/1000 if args.clock=="backend" else float(meta["timestamp"].replace(",","."))/1000
    records.append([ts*1.e-9,stamp])
records=np.array(records)
acc=[]
for ts,blob in db.execute("select timestamp,data from messages where topic_id=(select id from topics where name like '%/Accel_0/imu/data') and timestamp between 54400000000 and 55600000000 order by id"):
    acc.append(struct.unpack_from("<3d",blob,228))
up=np.mean(acc,axis=0);up/=np.linalg.norm(up)
forward=np.array([0.,0.,1.])-up*up[2];forward/=np.linalg.norm(forward)
level=np.stack([forward,np.cross(up,forward),up])
r=np.genfromtxt(args.trajectory,names=True,delimiter=",",dtype=None,encoding="ascii")
stamps=r["stamp_ns"].astype(np.float64)*1.e-9
pos=np.column_stack([r[k] for k in ["x_m","y_m","z_m"]])
q=Rotation.from_quat(np.column_stack([r[k] for k in ["qx","qy","qz","qw"]]))
orientation=Slerp(stamps,q)
lever=np.array([-.00552000012249,.00510000018403,.0117399999872])
def cam_pose(rec):
    stamp=records[np.abs(records[:,0]-rec).argmin(),1]
    if stamp<stamps[0] or stamp>stamps[-1]:
        return None
    imuc=np.array([np.interp(stamp,stamps,v) for v in pos.T])
    ori=orientation(stamp)
    return imuc+ori.apply(lever),ori


anchor=np.genfromtxt(root/(args.bag.stem+"-anchor-stereo.csv"),names=True,delimiter=",")
anchor=anchor[anchor["reference_recorder_s"]==55.]
p0,R0=cam_pose(55.)
rows=[]
for row in anchor:
    t=row["target_recorder_s"]
    pose=cam_pose(t)
    if pose is None:
        continue
    pred=level@R0.inv().apply(pose[0]-p0)
    truth=np.array([row[k] for k in ["forward_ref_m","left_ref_m","up_ref_m"]])
    rows.append([t,*pred,*truth,row["inliers"],row["median_reprojection_px"]])
v=np.array(rows)
out=root/(args.trajectory.parent.name+"-visual-check.csv")
np.savetxt(out,v,delimiter=",",header="recorder_s,vio_forward_m,vio_left_m,vio_up_m,pnp_forward_m,pnp_left_m,pnp_up_m,inliers,median_reprojection_px",comments="")
error=v[:,1:4]-v[:,4:7]
def stats(include):
    e=error[include]
    return dict(n=len(e),rms_by_axis_m=np.sqrt(np.mean(e**2,axis=0)).tolist(),
                median_norm_m=np.median(np.linalg.norm(e,axis=1)).item())
d=dict(run=args.trajectory.parent.name,clock=args.clock,all=stats(v[:,0]>0),
       startup=stats((v[:,0]>2)&(v[:,0]<57)),moving=stats(v[:,0]>=58),
       late_pairs=[dict(seconds=r[0],vio=r[1:4].tolist(),pnp=r[4:7].tolist(),inliers=int(r[7])) for r in v
                   if min(abs(r[0]-m) for m in (59,62,64,69.5))<.06])
(out.with_suffix(".json")).write_text(json.dumps(d,indent=2),encoding="utf-8")
print(json.dumps(d))
