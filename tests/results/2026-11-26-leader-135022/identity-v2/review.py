import json
from pathlib import Path
import cv2
import numpy as np
p=Path.cwd()
raw=np.memmap(p/'pairs.raw','uint8','r').reshape(-1,2,480,640)
src=p/'observations.json'
new=json.loads(src.read_text()) if src.exists() else [json.loads(s) for s in (p/'observations.partial.jsonl').read_text().splitlines()]
old=json.loads((p.parent/'observations.json').read_text())
def sheet(ticks,out,cols):
    times=np.array([r['t'] for r in new])
    tiles=[]
    for sec in ticks:
        k=int(np.argmin(abs(times-sec)))
        assert abs(times[k]-sec)<.4
        r=new[k]
        im=cv2.cvtColor(raw[r['index'],0,::-1,::-1],cv2.COLOR_GRAY2BGR)
        for box,color in [(old[k]['box'],(255,150,65)),(r['box'],(82,245,92))]:
            if box:
                x,y,w,h=box
                cv2.rectangle(im,(x,y),(x+w,y+h),color,3)
        im=cv2.resize(im,(320,240))
        cv2.rectangle(im,(0,0),(155,23),(23,24,24),-1)
        cv2.putText(im,f'{int(sec)//60:02d}:{sec%60:04.1f} {r["source"]}',(4,18),0,.52,(255,255,255),1,cv2.LINE_AA)
        tiles.append(im)
    while len(tiles)%cols: tiles.append(np.zeros_like(tiles[0]))
    cv2.imwrite(out,np.vstack([np.hstack(tiles[i:i+cols]) for i in range(0,len(tiles),cols)]))
sheet([287.9,290.58,291.18,291.48,295.4,297,300,302.38,303,304,307,320],'switch.jpg',4)
if src.exists():
    sheet(list(range(140,621,20)),'audit.jpg',5)
