from pathlib import Path
import struct, sys, bisect,json
import numpy as np
path=Path(sys.argv[1]); mode=sys.argv[2]
origin=1795437180.4685376
imu=[]; images=[]
with path.open('rb') as source:
 while mark:=source.read(1):
  stamp=struct.unpack('<d',source.read(8))[0]
  if mark==b'I': imu.append(stamp);source.seek(48,1)
  else: images.append(stamp);source.seek(640*480*2,1)
imu=np.array(imu); mask=np.ones(len(imu),dtype=bool)
if mode.startswith('inj'):
 for j in np.flatnonzero((np.diff(imu)>.025)&(imu[:-1]>origin+42)&(imu[:-1]<origin+47)):
  a,b=imu[j:j+2]-24
  mask&=~((imu>a)&(imu<b))
imes=imu[mask];k=0;omit=[]
with path.open('rb') as src:
 while kind:=src.read(1):
  time_raw=src.read(8);s=struct.unpack('<d',time_raw)[0]
  data=src.read(48 if kind==b'I' else 640*480*2)
  if mode.startswith('inj') and s-origin>40:break
  if kind==b'I':
   allow=mask[k];k+=1
   if not allow:continue
  elif mode in ('gate','inj_gate'):
   idx=bisect.bisect_left(imes,s)
   if idx==0 or idx>=len(imes) or imes[idx]-imes[idx-1]>.025:
    omit.append(s-origin);continue
  sys.stdout.buffer.write(kind+time_raw+data)
Path(mode+'-omit.json').write_text(json.dumps(omit))

