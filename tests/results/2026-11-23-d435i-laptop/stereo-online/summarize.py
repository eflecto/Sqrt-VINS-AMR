"""Measure transport, processing cost, continuity and stereo-to-stereo agreement."""
import argparse
import collections
import csv
import json
from pathlib import Path
import sqlite3
import struct

import numpy as np
from scipy.spatial.transform import Rotation


def percentiles(xs):
    arr=np.asarray(xs,dtype=float)
    arr=arr[np.isfinite(arr)]
    return None if not len(arr) else dict(zip(["median","p95","p99","max"],np.percentile(arr,[50,95,99,100]).tolist()))


def read_metadata(bag):
    conn=sqlite3.connect(bag.resolve().as_uri()+"?mode=ro",uri=True)
    ids=dict(conn.execute("select name,id from topics"))
    key=next(k for k in ids if "/Infrared_1/image/metadata" in k)
    records=[]
    for stamp,b in conn.execute("select timestamp,data from messages where topic_id=? order by id",(ids[key],)):
        meta=dict(a.split("=",1) for a in b[8:].strip(b"\0").decode().split(";") if "=" in a)
        records.append((stamp*1.e-9,(int(meta["Backend Timestamp"])-14)*.001))
    key=next(k for k in ids if "/Accel_0/imu/data" in k)
    accel=[struct.unpack_from("<3d",b,228) for b, in conn.execute(
        "select data from messages where topic_id=? and timestamp between 54400000000 and 55600000000 order by id",(ids[key],))]
    up=np.mean(accel,axis=0);up/=np.linalg.norm(up)
    f=np.array([0.,0.,1.])-up*up[2];f/=np.linalg.norm(f)
    return np.array(records),np.stack([f,np.cross(up,f),up])


def summarize(trajectory,bag):
    root=Path(__file__).resolve().parent
    r=list(csv.DictReader(trajectory.open()))
    s=np.array([float(x["stamp_s"]) for x in r])
    valid=np.array([np.isfinite(float(x["optical_x_m"])) for x in r])
    n=len(r)
    meta,level=read_metadata(bag)
    conf=dict(status=dict(collections.Counter(x["status"] for x in r)), pairs=len(r),
              source_pairs=len(meta),input_times_not_processed=len(set(np.rint(meta[:,1]*1000))-set(np.rint(s*1000))),
              different_segments=len(set(x["segment"] for x in r if x["segment"]!="-1")), poses=int(valid.sum()),
              effective_pose_hz=float((valid.sum()-1)/(s[valid][-1]-s[valid][0])),
              max_gap_between_valid_poses_s=float(np.diff(s[valid]).max()),
              keyframes=sum(x["keyframe"]=="1" for x in r),compute_ms=percentiles([x["compute_ms"] for x in r]),
              replay_lag_relative_first_ms=percentiles([x["lag_ms"] for x in r]),
              median_inliers=int(np.median([int(x["inliers"]) for x in r if int(x["inliers"])>0])),
              first_stamp_s=s[0],last_stamp_s=s[-1])
    good=[x for i,x in enumerate(r) if valid[i]]
    t=s[valid]
    q=Rotation.from_quat(np.array([[float(x[k]) for k in ["qx","qy","qz","qw"]] for x in good]))
    p=np.array([[float(x[k]) for k in ["optical_x_m","optical_y_m","optical_z_m"]] for x in good])
    def nearest(rec):
        img=meta[np.abs(meta[:,0]-rec).argmin(),1]
        i=int(np.abs(t-img).argmin())
        return i if abs(t[i]-img)<.12 else None
    base=nearest(55.)
    if base is not None:
        local=(level@q[base].inv().apply(p-p[base]).T).T
        in_segment=np.array([x["segment"]==good[base]["segment"] for x in good])
        conf["from_55s_same_segment"]={"final_forward_left_up_m":local[in_segment][-1].tolist(),
                                      "peak_abs_forward_left_up_m":abs(local[in_segment]).max(axis=0).tolist()}
        visual_path=next((root.parent/"time-alignment").glob("*anchor-stereo.csv"))
        anchors=np.genfromtxt(visual_path,delimiter=",",names=True)
        comparison=[]
        for row in anchors[anchors["reference_recorder_s"]==55.]:
            i=nearest(row["target_recorder_s"])
            if i is None or not in_segment[i]:
                continue
            truth=[row[c] for c in ["forward_ref_m","left_ref_m","up_ref_m"]]
            comparison.append([row["target_recorder_s"],*local[i],*truth,row["inliers"]])
        if comparison:
            cr=np.array(comparison)
            e=cr[:,1:4]-cr[:,4:7]
            conf["direct_pnp"]={"n":len(cr),"rms_forward_left_up_m":np.sqrt(np.mean(e**2,axis=0)).tolist(),
                                "last_recorder_s":cr[-1,0],"online_last":cr[-1,1:4].tolist(),"offline_last":cr[-1,4:7].tolist()}
            np.savetxt(trajectory.with_suffix(".comparison.csv"),cr,delimiter=",",
                       header="recorder_s,online_forward,online_left,online_up,anchor_forward,anchor_left,anchor_up,inliers",comments="")
    trajectory.with_suffix(".summary.json").write_text(json.dumps(conf,indent=2),encoding="utf8")
    print(json.dumps(conf))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("trajectory",type=Path)
    p.add_argument("sdk_bag",type=Path)
    args=p.parse_args()
    summarize(args.trajectory,args.sdk_bag)
