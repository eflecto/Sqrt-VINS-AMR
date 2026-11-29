"""Export decimated camera-frame accelerometer measurements to orient independent segments."""
import csv
from pathlib import Path
import sqlite3
import struct
import sys

db=sqlite3.connect(Path(sys.argv[1]).resolve().as_uri()+"?mode=ro",uri=True)
ids=dict(db.execute("select name,id from topics"))
key=next(k for k in ids if "/Accel_0/imu/metadata" in k)
sql="select timestamp,data from messages where topic_id=? order by id"
with open(sys.argv[2],"w",newline="") as o:
    wr=csv.writer(o);wr.writerow(["epoch_s","ax","ay","az"])
    last=0
    for (ti,m),(tj,p) in zip(db.execute(sql,(ids[key],)),db.execute(sql,(ids[key[:-8]+"data"],)),strict=True):
        assert ti==tj
        meta=dict(k.split("=",1) for k in m[8:].strip(b"\0").decode().split(";") if "=" in k)
        if meta["timestamp_domain"] not in ("System Time","Global Time"):
            continue
        stamp=float(meta["timestamp"].replace(",","."))*1.e-3
        if stamp>=last+.045:
            wr.writerow([stamp,*struct.unpack_from("<3d",p,228)]);last=stamp
