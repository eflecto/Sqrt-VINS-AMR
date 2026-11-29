"""Stream a D435i SDK DB3, or the project's stereo/IMU staging binary, in time order."""
import argparse
import csv
import json
from pathlib import Path
import sqlite3
import struct
import time

import numpy as np
from scipy.spatial.transform import Rotation

from stereo_vo import StereoOdometry


def db3_pairs(path):
    db=sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)
    ids=dict(db.execute("select name,id from topics"))
    def rows(side):
        meta=next(k for k in ids if "/"+side+"/" in k and k.endswith("/metadata"))
        query="select timestamp,data from messages where topic_id=? order by id"
        for (ta,a),(tb,b) in zip(db.execute(query,(ids[meta],)),db.execute(query,(ids[meta[:-8]+"data"],)),strict=True):
            assert ta==tb
            fields=dict(x.split("=",1) for x in a[8:].strip(b"\0").decode().split(";") if "=" in x)
            yield int(fields["Frame number"]), (int(fields["Backend Timestamp"])-14)*1.e-3, np.frombuffer(b[-307200:],np.uint8).reshape(480,640)
    try:
        for a,b in zip(rows("Infrared_1"),rows("Infrared_2"),strict=True):
            assert a[:2]==b[:2]
            yield a[1],a[2],b[2]
    finally:
        db.close()


def bin_pairs(path):
    with path.open("rb") as s:
        while marker:=s.read(1):
            if marker==b"I":
                s.seek(56,1)
                continue
            if marker!=b"C":
                raise ValueError("Unexpected marker")
            stamp,=struct.unpack("<d",s.read(8))
            imgs=np.frombuffer(s.read(614400),np.uint8).reshape(2,480,640)
            yield stamp, imgs[0], imgs[1]


HEADER=["stamp_s","segment","status","inliers","tracked","reprojection_px","keyframe","compute_ms","lag_ms",
        "optical_x_m","optical_y_m","optical_z_m","qx","qy","qz","qw"]
def fields(r,lag):
    if r.pose is None:
        pose=[np.nan]*7
    else:
        pose=[*r.pose[:3,3],*Rotation.from_matrix(r.pose[:3,:3]).as_quat()]
    return [r.stamp,r.segment,r.status,r.inliers,r.tracked,r.reprojection_px,int(r.keyframe),r.compute_ms,lag,*pose]


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("file",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--pace",action="store_true")
    ap.add_argument("--features",type=int,default=430)
    ap.add_argument("--threads",type=int,default=2)
    args=ap.parse_args()
    alg=StereoOdometry(args.features,args.threads)
    reader=db3_pairs(args.file) if args.file.suffix==".db3" else bin_pairs(args.file)
    with args.out.open("w",newline="") as out:
        w=csv.writer(out)
        w.writerow(HEADER)
        wall0=None
        for ts,l,r in reader:
            if wall0 is None:
                wall0=time.perf_counter()
                t0=ts
            deadline=wall0+ts-t0
            if args.pace:
                remain=deadline-time.perf_counter()
                if remain>0:
                    time.sleep(remain)
            estimate=alg.step(ts,l,r)
            w.writerow(fields(estimate,(time.perf_counter()-deadline)*1.e3 if args.pace else np.nan))
    print(json.dumps({"wall_time_s":time.perf_counter()-wall0,"capture_s":ts-t0,
                      "paced":args.pace,"features":args.features,"threads":args.threads}))
