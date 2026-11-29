from pathlib import Path
import numpy as np,struct,json
origin=1795437180.4685376
arr=[]
with open('../full.bin','rb') as f:
 while k:=f.read(1):
  timestamp=struct.unpack('<d',f.read(8))[0]
  if k==b'I':arr.append([timestamp,*struct.unpack('<6d',f.read(48))])
  else:f.seek(640*480*2,1)
a=np.array(arr);np.savez_compressed('samples.npz',imu=a)
for start,end in [(35,40),(42,47),(220,235),(235,240),(240,245),(245,250),(250,255),(255,260),(260,265),(270,290)]:
 v=a[(a[:,0]-origin>=start)&(a[:,0]-origin<end),1:]
 print(start,end,'anglemax axes',np.round(np.max(abs(v[:,:3]),axis=0),3),'accmax',round(float(np.linalg.norm(v[:,3:],axis=1).max()),2),'gyro_med',round(float(np.median(np.linalg.norm(v[:,:3],axis=1))),3))
