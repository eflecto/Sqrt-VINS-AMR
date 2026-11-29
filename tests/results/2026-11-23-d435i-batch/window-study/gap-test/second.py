import numpy as np, cv2,struct,json
from pathlib import Path
origin=1795437180.4685376
targets=[235,240,243,245,246,247,248,249,250,252,255,260,265,270,280,292,299,310,320,335]
source=open('../full.bin','rb');captured=[];index=0
while mark:=source.read(1):
 t=struct.unpack('<d',source.read(8))[0]-origin
 if mark==b'I':source.seek(48,1);continue
 if index<len(targets) and t>=targets[index]:
  im=np.frombuffer(source.read(640*480),np.uint8).reshape(480,640);source.seek(640*480,1)
  v=cv2.resize(im,(256,192));cv2.putText(v,f'{t:.2f}',(8,22),cv2.FONT_HERSHEY_SIMPLEX,.6,255,2)
  captured.append(v);index+=1
 else:source.seek(640*480*2,1)
 if index==len(targets):break
cv2.imwrite('second.jpg',np.vstack([np.hstack(captured[k:k+5]) for k in range(0,20,5)]))
g=json.loads(Path('gaps.json').read_text()); print('imu',[(a,b,d) for a,b,d in g['imu'] if 225<a<263]);print('cam',[(a,b,d) for a,b,d in g['cam'] if 240<a<255]);print('bins',[(r['t'],r['cam'],round(r['median_wnorm'],3)) for r in g['bins'] if 225<=r['t']<=265])
