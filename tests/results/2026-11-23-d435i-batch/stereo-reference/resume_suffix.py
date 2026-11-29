"""Replay a suffix with overlap after a Pi reboot; import the same causal estimator."""
import argparse
import csv
import sqlite3
from pathlib import Path

import numpy as np
from replay import HEADER,fields
from stereo_vo import StereoOdometry


p=argparse.ArgumentParser()
p.add_argument("db",type=Path)
p.add_argument("out",type=Path)
p.add_argument("minimum_recorder_s",type=float)
arg=p.parse_args()
db=sqlite3.connect(arg.db.resolve().as_uri()+"?mode=ro",uri=True)
ids=dict(db.execute("select name,id from topics"))
def frames(side):
    meta=next(k for k in ids if "/"+side+"/" in k and k.endswith("/metadata"))
    sql="select timestamp,data from messages where topic_id=? and timestamp>=? order by id"
    lower=int(arg.minimum_recorder_s*1.e9)
    for (t1,m),(t2,payload) in zip(db.execute(sql,(ids[meta],lower)),db.execute(sql,(ids[meta[:-8]+"data"],lower)),strict=True):
        assert t1==t2
        f=dict(k.split("=",1) for k in m[8:].strip(b"\0").decode().split(";") if "=" in k)
        yield int(f["Frame number"]), (int(f["Backend Timestamp"])-14)*.001, np.frombuffer(payload[-307200:],np.uint8).reshape(480,640)
alg=StereoOdometry(430,1)
with arg.out.open("w",newline="") as o:
    wr=csv.writer(o);wr.writerow(HEADER)
    for x,y in zip(frames("Infrared_1"),frames("Infrared_2"),strict=True):
        if x[0]!=y[0]:
            raise ValueError("Mismatched stereo counters at suffix boundary")
        wr.writerow(fields(alg.step(x[1],x[2],y[2]),np.nan))
