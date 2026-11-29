"""Rank separated, visually similar views for independent full-resolution checks."""
import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np


def main():
    zip_path,output=map(Path,sys.argv[1:3])
    max_time=float(sys.argv[3]) if len(sys.argv)>3 else float("inf")
    min_sep=float(sys.argv[4]) if len(sys.argv)>4 else 90.
    descriptors=[]
    with zipfile.ZipFile(zip_path) as z:
        index=json.loads(z.read("index.json"))
        frames=sorted(int(i) for i in index)
        origin=int(index[str(frames[0])])*1.e-9
        frames=[i for i in frames if int(index[str(i)])*1.e-9-origin<=max_time]
        stamps=np.array([int(index[str(i)])*1.e-9 for i in frames])
        for i in frames:
            image=cv2.imdecode(np.frombuffer(z.read(f"{i}.jpg"),np.uint8),0)
            small=cv2.resize(image[20:365,10:630],(48,28),interpolation=cv2.INTER_AREA).astype(np.float32)
            small-=cv2.GaussianBlur(small,(7,7),2.5)
            norm=float(np.linalg.norm(small))
            descriptors.append((small/(norm+1.e-8)).ravel())
    desc=np.array(descriptors)
    scores=desc@desc.T
    sep=stamps[None,:]-stamps[:,None]
    scores[sep<min_sep]=-1
    order=np.argsort(scores.ravel())[::-1]
    selected=[]
    for off in order:
        i,j=np.unravel_index(off,scores.shape)
        if scores[i,j]<.45 or len(selected)>=18:break
        if any(abs(i-u)<16 and abs(j-v)<16 for u,v in selected):continue
        if sum(abs(i-u)<17 or abs(i-v)<17 for u,v in selected)>=3:continue
        if sum(abs(j-u)<17 or abs(j-v)<17 for u,v in selected)>=3:continue
        # Require an intervening change of scene. A continued stationary
        # observation in a single long stop is not a traversal or a return.
        intermediate=desc[i+8:j-8:8]@desc[i]
        if not len(intermediate) or np.quantile(intermediate,.10)>.55:continue
        selected.append((i,j))
    results=[dict(reason=f"appearance revisit {n+1}",pair=[float(stamps[i]),float(stamps[j])],
                  thumbnail_similarity=float(scores[i,j]),elapsed_s=float(sep[i,j])) for n,(i,j) in enumerate(selected)]
    output.write_text(json.dumps(results,indent=2))
    print("Source views",len(stamps),"number of selected pairs",len(results))
    for row in results[:6]:print(row["reason"],row["thumbnail_similarity"],row["elapsed_s"])


if __name__=="__main__":
    main()
