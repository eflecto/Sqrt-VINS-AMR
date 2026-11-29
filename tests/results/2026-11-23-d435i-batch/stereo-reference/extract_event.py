"""Export sparse metric stereo pairs from the second occlusion of the 15:32:58 capture."""
import struct
import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np

origin=1795437180.4685376
cv2.setNumThreads(1)
last=-1.e6
requested={round(x*1000) for pair in json.loads(Path(sys.argv[3]).read_text()) for x in pair} if len(sys.argv)>3 else None
with open(sys.argv[1],"rb") as src,zipfile.ZipFile(sys.argv[2],"w") as out:
    while m:=src.read(1):
        ts=struct.unpack("<d",src.read(8))[0]
        if m==b"I":
            src.seek(48,1)
            continue
        if m!=b"C":
            raise ValueError(m)
        t=ts-origin
        if requested is None and t>258.:
            break
        if (requested is None and (t<239. or t-last<.225)) or (requested is not None and round(ts*1000) not in requested):
            src.seek(614400,1)
            continue
        last=t
        for side in ("L","R"):
            frame=np.frombuffer(src.read(307200),np.uint8).reshape(480,640)
            ok,jpg=cv2.imencode(".jpg",frame,[cv2.IMWRITE_JPEG_QUALITY,96])
            assert ok
            out.writestr(f"{ts:.6f}-{side}.jpg",jpg.tobytes())
