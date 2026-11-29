"""Take eight individual database pairs with indexed lookups; leave original SDK bag untouched."""
import sqlite3
import sys
import zipfile
from pathlib import Path

root=Path(sys.argv[1]).resolve()
d=sqlite3.connect(root.as_uri()+"?mode=ro",uri=True)
topics=dict(d.execute("select name,id from topics"))
origin=1795437689.4342124
with zipfile.ZipFile(sys.argv[2],"w",compression=zipfile.ZIP_DEFLATED,compresslevel=2) as archive:
    for target in [0.0288,1,5,10,15,20,25,26.0348]:
        for side in (1,2):
            meta=next(k for k in topics if f"/Infrared_{side}/image/metadata" in k)
            options=[]
            for storage,blob in d.execute("select timestamp,data from messages where timestamp between ? and ? and topic_id=?",
                                          (int((target-.25)*1.e9),int((target+.25)*1.e9),topics[meta])):
                fields=dict(x.split("=",1) for x in blob[8:].strip(b"\0").decode().split(";") if "=" in x)
                stamp=(int(fields["Backend Timestamp"])-4)*.001
                options.append((abs(stamp-origin-target),storage,stamp,int(fields["Frame number"])))
            difference,store,stamp,number=min(options)
            assert difference<.055
            payload,=d.execute("select data from messages where timestamp=? and topic_id=?",(store,topics[meta[:-8]+"data"])).fetchone()
            archive.writestr(f"{stamp:.6f}-{number}-{side}.raw",payload[-307200:])
