"""Replay the field stereo subset using the Sirius YOLO/KCF tracker and saved VIO poses."""
import argparse
from collections import deque
import csv
import json
import os
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation
from sirius_perception import tracker as tracking
from sirius_perception.identity_tracker import IdentityTracker

parser = argparse.ArgumentParser()
parser.add_argument('--stride', type=int, default=2)
parser.add_argument('--paced', action='store_true')
parser.add_argument('--field-dir', type=Path, help='Directory containing vio/input.json, vio/state.csv and extract.json')
parser.add_argument('--out',type=Path,default=Path('observations.json'))
parser.add_argument('--duration',type=float,help='Process the initial N seconds')
parser.add_argument('--arm-at',type=float,default=0,help='Time in seconds when the follow mission is enabled')
parser.add_argument('--checkpoint', type=Path, help='Save completed observations in blocks of 300')
parser.add_argument('--rotate180',action='store_true',help='Upright view for tracking on an inverted camera mount')
parser.add_argument('--reid-model',type=Path)
args = parser.parse_args()
runtime = Path.home()/'sirius_ws/benchmarks/runtime-20261121'
sys.path.insert(0,str(runtime))
from arm_candidate import Arm

class Detector(Arm):
    def run(self, names, inputs):
        return super().run(inputs['pixel_values'])

# Keep the production association, KCF and candidate ranking. Replace the inference backend only.
tracking.ort.InferenceSession = lambda *a, **kw: Detector()
tracker = (IdentityTracker('',reid_model_path=args.reid_model,detection_interval=3,score_threshold=.35)
           if args.reid_model else tracking.PersonTracker('', detection_interval=3, score_threshold=.35))
detected = []
detect = tracker.detect
def remember(rgb):
    detected[:] = detect(rgb)
    return detected
tracker.detect = remember
cv2.setNumThreads(1)
base = Path.home()/'sqrtvins_ws/recordings/2026-11-23/field-static-4s-last/project-results/pi-d435i-195051-643277'
if args.field_dir:
    base=args.field_dir
    origin=json.loads((base/'vio/input.json').read_text())['first_header_ns'][1]
else:
    origin = int(next(csv.DictReader((base/'images/left.csv').open()))['stamp_ns'])
states = np.genfromtxt(base/'vio/state.csv', names=True, delimiter=',')
st = states['stamp_s']
rot = Rotation.from_quat(np.column_stack([states[n] for n in ('qx','qy','qz','qw')])).as_matrix()
pos = np.column_stack([states[n] for n in 'xyz'])
lever = np.array([-.00552000012249,.00510000018403,.0117399999872])
data = np.memmap('pairs.raw', 'uint8', 'r').reshape(-1,2,480,640)
times = sorted(np.loadtxt('time.csv', dtype=np.int64, delimiter=',').tolist())
stereo = cv2.StereoSGBM_create(minDisparity=0,numDisparities=32,blockSize=5,P1=200,P2=800,
    uniquenessRatio=12,speckleWindowSize=40,speckleRange=1,disp12MaxDiff=1)
fx=384.845703125
baseline=.05033440515399
cx,cy=315.533721924,242.486587524
if args.field_dir:
    calibration=json.loads((base/'extract.json').read_text())['calibration']
    lp=calibration['/camera/camera/infra1/camera_info']
    rp=calibration['/camera/camera/infra2/camera_info']
    assert np.allclose(np.array(lp)[[0,2,5,6]],np.array(rp)[[0,2,5,6]]) and abs(lp[0]-lp[5])<1e-3
    fx,cx,cy=lp[0],lp[2],lp[6]
    if rp[3]!=lp[3]:
        baseline=abs((lp[3]-rp[3])/fx)
def measure(left,right):
    # Half-resolution disparity in pixels of the resized image.
    views=[cv2.resize(v,(320,240),interpolation=cv2.INTER_AREA) for v in (left,right)]
    disp=stereo.compute(*views).astype(np.float32)/16
    z=np.zeros_like(disp)
    np.divide(fx*.5*baseline,disp,out=z,where=disp>0)
    return cv2.resize(z,(640,480),interpolation=cv2.INTER_NEAREST)

rows=[]
if args.checkpoint:
    args.checkpoint.write_text('')
saved=0
first_xy=None
window=deque()
segment=0
last_knot=None
matcher=cv2.StereoSGBM_create(minDisparity=0,numDisparities=64,blockSize=5,P1=200,P2=800,
    uniquenessRatio=12,speckleWindowSize=40,speckleRange=1,disp12MaxDiff=1)
def torso_range(box):
    x,y,w,h=box
    u,v=int(x+.3*w),int(y+.25*h)
    a,b=int(x+.7*w),int(y+.65*h)
    if args.rotate180:
        u,a=640-a,640-u
        v,b=480-b,480-v
    x0,y0=max(0,u-70),max(0,v-6)
    sl=np.s_[y0:min(480,b+6),x0:min(640,a+6)]
    if left[sl].shape[1]<=68:
        return None
    patch=matcher.compute(left[sl],right[sl])[v-y0:b-y0,u-x0:a-x0]/16
    good=patch[(patch>=2)&(patch<63)]
    if len(good)<max(20,.25*patch.size):
        return None
    disparity=np.median(good)
    if np.median(abs(good-disparity))>max(.75,.12*disparity):
        return None
    return float(fx*baseline/disparity)

def appearance(box):
    x,y,w,h=box
    torso=upright[int(y+.20*h):int(y+.70*h),int(x+.25*w):int(x+.75*w)]
    hist=np.histogram(torso,bins=16,range=(0,256))[0].astype(float)
    return np.sqrt(hist/max(1,hist.sum()))

last_world=None
gallery=deque(maxlen=12)
last_verified=0
last_point=0
matches=0
candidate_world=None
last_center_3d=None
clock0=time.perf_counter()
for stamp, index in times[::args.stride]:
    if args.duration and (stamp-origin)*1e-9>=args.duration:
        break
    due=clock0+(stamp-times[0][0])*1e-9-args.arm_at
    if args.paced:
        time.sleep(max(0,due-time.perf_counter()))
    start=time.perf_counter()
    left,right=data[index]
    if (stamp-origin)*1e-9<args.arm_at:
        rows.append(dict(t=(stamp-origin)*1e-9,index=index,stamp=stamp,state='STANDBY',source='NONE',
                         box=None,det=[],id=0,ms=0,rotate180=args.rotate180))
        continue
    upright=cv2.rotate(left,cv2.ROTATE_180) if args.rotate180 else left
    rgb=cv2.cvtColor(upright,cv2.COLOR_GRAY2RGB)
    depth=measure(left,right) if tracker.state=='SEARCHING' and tracker.frame_count%tracker.interval==0 else None
    if depth is not None and args.rotate180:
        depth=cv2.rotate(depth,cv2.ROTATE_180)
    detected.clear()
    j=int(np.argmin(abs(st-stamp*1e-9)))
    valid_pose=abs(st[j]-stamp*1e-9)<.025
    cam=pos[j]+rot[j]@lever
    def displacement(box,z):
        x,y,w,h=box
        u,v=x+.5*w,y+.45*h
        if args.rotate180:
            u,v=639-u,479-v
        return rot[j]@(z*np.array([(u-cx)/fx,(v-cy)/fx,1]))
    if not args.reid_model and tracker.state=='LOST' and len(rows)%tracker.interval==0:
        proposals=[]
        for candidate,score in tracker.detect(rgb):
            z=torso_range(candidate)
            if not valid_pose or z is None or last_world is None or not gallery:
                continue
            pt=(cam+displacement(candidate,z))[:2]
            dist=np.linalg.norm(pt-last_world)
            similarity=max(appearance(candidate)@ref for ref in gallery)
            gap=(stamp-last_point)*1e-9
            pred=rot[j].T@(last_center_3d-cam)
            x,y,w,h=candidate
            projected=False
            if pred[2]>.5:
                u=cx+fx*pred[0]/pred[2]
                v=cy+fx*pred[1]/pred[2]
                if args.rotate180:
                    u,v=639-u,479-v
                projected=(abs(x+w*.5-u)<max(18,w*.85) and abs(y+h*.45-v)<max(15,h*.45))
            near=dist<min(2.2,.8+2*gap)
            if gap<=5 and (near or (projected and dist<2.5)) and similarity>.88:
                proposals.append((pt,candidate,score))
        if len(proposals)==1:
            pt,candidate,score=proposals[0]
            matches=matches+1 if candidate_world is not None and np.linalg.norm(pt-candidate_world)<2 else 1
            candidate_world=pt
            if matches>=2:
                tracker.tracker=cv2.TrackerKCF_create()
                tracker.tracker.init(rgb,candidate)
                tracker.state,tracker.box,tracker.last_score='TRACKING',candidate,score
                tracker.frame_count=1
                last_verified=stamp
                matches=0
        else:
            matches=0
    result=tracker.update(rgb,stamp,depth,1.)
    box=result['box']
    if result['source'] in ('YOLO','REID'):
        if not args.reid_model:
            gallery.append(appearance(box))
        last_verified=stamp
    row=dict(t=(stamp-origin)*1e-9,index=index,stamp=stamp,state=result['state'],source=result['source'],
             box=box,det=detected.copy(),id=result['target_id'])
    if args.rotate180:
        row['rotate180']=True
    if valid_pose:
        ahead=rot[j,:2,2].copy()
        ahead/=np.linalg.norm(ahead)
        basis=np.array([ahead,[-ahead[1],ahead[0]]])
        if first_xy is None:
            first_xy,first_basis=cam[:2].copy(),basis.copy()
        row['robot']=(first_basis@(cam[:2]-first_xy)).tolist()
        row['heading']=(first_basis@ahead).tolist()
        if box:
            z=torso_range(box)
            if z is not None:
                delta=displacement(box,z)[:2]
                row['local']=(basis@delta).tolist()
                row['world']=(first_basis@(cam[:2]+delta-first_xy)).tolist()
                if stamp-last_verified<.4e9:
                    last_world=cam[:2]+delta
                    last_point=stamp
                    last_center_3d=cam+displacement(box,z)
    if 'world' in row:
        if not window:
            segment+=1
            last_knot=None
        window.append((stamp,np.asarray(row['world'])))
        while stamp-window[0][0]>420_000_000:
            window.popleft()
        if len(window)>=3:
            point=np.median([p for _,p in window],axis=0)
            step=np.linalg.norm(point-last_knot) if last_knot is not None else 0.
            if step>1.25:
                segment+=1
            if last_knot is None or step>=.30:
                last_knot=point
                row['knot']=point.tolist()
        row['segment']=segment
    else:
        window.clear()
    row['ms']=(time.perf_counter()-start)*1000
    if args.paced:
        row['latency_ms']=(time.perf_counter()-due)*1000
    rows.append(row)
    if len(rows)%300==0:
        if args.checkpoint:
            with args.checkpoint.open('a') as stream:
                for observation in rows[saved:]:
                    stream.write(json.dumps(observation)+'\n')
                stream.flush()
                os.fsync(stream.fileno())
            saved=len(rows)
        recent=rows[-300:]
        print(f"video_s={row['t']:.1f} frames={len(rows)} track={sum(bool(v['box']) for v in recent)} "
              f"metric={sum('world' in v for v in recent)} state={row['state']}",flush=True)
args.out.write_text(json.dumps(rows))
from collections import Counter
ms=np.array([r['ms'] for r in rows])
print(len(rows),Counter(r['state'] for r in rows),'YOLO hits',sum(bool(r['det']) for r in rows),
      'positions',sum('world' in r for r in rows),'ms avg,p95',ms.mean(),np.percentile(ms,95),flush=True)
