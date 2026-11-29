"""Collect every 30th left frame from the exported MJPEG; support incomplete index."""
import csv
import json
import struct
import sys
import zipfile
from pathlib import Path


def main():
    folder,out=map(Path,sys.argv[1:3])
    with (folder/"left.csv").open() as stream:
        rows=list(csv.reader(stream))[1:]
    written={}
    with (folder/"left.avi").open("rb") as avi, zipfile.ZipFile(out,"w") as dest:
        prefix=avi.read(1_048_576)
        pos=prefix.index(b"movi00dc")+4
        avi.seek(pos)
        i=0
        while i<len(rows):
            header=avi.read(8)
            if len(header)<8:break
            code,size=struct.unpack("<4sI",header)
            if code in (b"idx1",b"ix00"):
                break
            if code!=b"00dc":
                raise ValueError(f"Unexpected {code!r} at {avi.tell()-8}")
            if i%30 == 0:
                data=avi.read(size)
                if len(data)<size:break
                if data[:2]!=b"\xff\xd8":raise ValueError("Invalid MJPEG payload")
                stamp=rows[i][1]
                dest.writestr(f"{i}.jpg",data)
                written[i]=stamp
            else:avi.seek(size,1)
            avi.seek(size%2,1)
            i+=1
        dest.writestr("index.json",json.dumps(written))
    print("Recovered",len(written),"sampled views through frame",i)


if __name__=="__main__":
    main()
