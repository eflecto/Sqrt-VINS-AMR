import cv2,numpy as np,struct,json
from pathlib import Path
cv2.setNumThreads(1);cv2.setRNGSeed(32)
f = 384.845703125
pp = np.array([315.533721924, 242.486587524])
K = np.array([[f,0,pp[0]],[0,f,pp[1]],[0,0,1]])
baseline = 0.05033440515399
flow_params = dict(winSize=(21,21), maxLevel=3,
                   criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 20, 0.015))


def track(a, b, original):
    result, s1, _ = cv2.calcOpticalFlowPyrLK(a, b, original, None, **flow_params)
    back, s2, _ = cv2.calcOpticalFlowPyrLK(b, a, result, None, **flow_params)
    return result.reshape(-1,2), s1.ravel().astype(bool) & s2.ravel().astype(bool) & (
        np.linalg.norm(original.reshape(-1,2) - back.reshape(-1,2), axis=1)<0.7)


def relative_pose(left, right, future):
    points = cv2.goodFeaturesToTrack(left, 600, 0.015, 10)
    if points is None or len(points)<8: return
    right_uv, ok1 = track(left, right, points)
    next_uv, ok2 = track(left, future, points)
    uv = points.reshape(-1,2)
    disparity = uv[:,0] - right_uv[:,0]
    keep = ok1 & ok2 & (abs(uv[:,1] - right_uv[:,1])<0.7) & (disparity>1.75) & (disparity<120)
    uv, next_uv, depth = uv[keep], next_uv[keep], (f*baseline/disparity[keep])[:,None]
    xyz = np.column_stack(((uv-pp)/f*depth, depth)).astype('float64')
    if len(xyz)<8:
        return
    ok,r,t,inliers = cv2.solvePnPRansac(xyz, next_uv, K, None, iterationsCount=100,
                                        reprojectionError=1.5, flags=cv2.SOLVEPNP_EPNP)
    if not ok or len(inliers)<8:
        return
    ii=inliers.ravel()
    r,t=cv2.solvePnPRefineLM(xyz[ii],next_uv[ii],K,None,r,t)
    return -r.ravel(), t.ravel(), len(ii), len(xyz)



origin=1795437180.4685376
ranges=[[239,243],[243,245],[245,246.5],[246.5,247.1],[247.1,247.7],[247.7,248.4],[248.4,249],[249,250],[250,251],[251,252]]
previous=None;rows=[]
with open('../full.bin','rb') as h:
 while tag:=h.read(1):
  t=struct.unpack('<d',h.read(8))[0]-origin
  if tag==b'I':h.seek(48,1);continue
  if t<239:h.seek(640*480*2,1);continue
  if t>252:break
  l=np.frombuffer(h.read(640*480),dtype=np.uint8).reshape(480,640);r=np.frombuffer(h.read(640*480),dtype=np.uint8).reshape(480,640)
  if previous is not None:
   p,t0=relative_pose(*previous[1:],l),previous[0]
   rows.append(dict(start=t0,end=t,inliers=int(p[2]) if p else 0,rad=p[0].tolist() if p else None,speed=float(np.linalg.norm(p[1])/(t-t0)) if p else None,white_fraction=float(np.mean(l>245)),dark_fraction=float(np.mean(l<15))))
  previous=(t,l,r)
Path('strict-step1.json').write_text(json.dumps(rows,indent=2))
for a,b in ranges:
 r=[x for x in rows if a<=x['end']<b];ok=[x for x in r if x['inliers']>=20];print(a,b,len(ok),len(r),[round(float(x),3) for x in [np.median([i['inliers'] for i in r]), max(i['white_fraction'] for i in r),max(i['dark_fraction'] for i in r)]])

