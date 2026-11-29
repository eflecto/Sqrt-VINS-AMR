"""Compare stereo-derived camera rotation with gyro over the same frame intervals."""
import argparse
import json
import sqlite3
import struct
from pathlib import Path

import cv2
import numpy as np
from scipy.integrate import cumulative_trapezoid
from scipy.spatial.transform import Rotation


root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("bag", type=Path)
parser.add_argument("--step", type=int, default=3)
args = parser.parse_args()
db = sqlite3.connect(args.bag.resolve().as_uri() + "?mode=ro", uri=True)
topics = dict(db.execute("select name,id from topics"))
cv2.setNumThreads(2)
cv2.setRNGSeed(42)


def frames(stream):
    metadata = next(name for name in topics if "/"+stream+"/" in name and name.endswith("/metadata"))
    query = "select timestamp,data from messages where topic_id=? order by id"
    data = db.execute(query, (topics[metadata.rsplit("/", 1)[0]+"/data"],))
    meta = db.execute(query, (topics[metadata],))
    for (s1, payload), (s2, info) in zip(data, meta, strict=True):
        assert s1 == s2
        fields = dict(x.split("=",1) for x in info[8:].strip(b"\0").decode().split(";") if "=" in x)
        if fields["timestamp_domain"] == "Hardware Clock":
            continue
        t = float(fields["timestamp"].replace(",","."))/1000
        back = int(fields["Backend Timestamp"])/1000
        yield t, back, int(fields["Frame number"]), payload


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


rotfile = root / (args.bag.stem+f"-rotations-step{args.step}.npz")
if not rotfile.exists():
    previous = None
    pairs = []
    for i, (left,right) in enumerate(zip(frames("Infrared_1"),frames("Infrared_2"), strict=True)):
        if i % args.step:
            continue
        assert left[:3] == right[:3]
        imgs = [np.frombuffer(raw[-307200:], np.uint8).reshape(480,640) for raw in (left[3], right[3])]
        if previous:
            l0, r0, p0 = previous
            result = relative_pose(l0, r0, imgs[0])
            if result is not None:
                angle, trans, good, valid = result
                pairs.append([p0[0],left[0],p0[1],left[1],*angle,*trans,good,valid])
        previous = imgs[0], imgs[1], left[:3]
    np.savez_compressed(rotfile, pairs=np.array(pairs))

pairs = np.load(rotfile)["pairs"]
imu = np.array([[t,*struct.unpack_from("<3d", raw,132)] for t,_,_,raw in frames("Gyro_0")])
origin = imu[0,0]
imu[:,0] -= origin
pairs[:,:4] -= origin
integ = cumulative_trapezoid(imu[:,1:], imu[:,0], axis=0, initial=0)
angles = pairs[:,4:7]
norm = np.linalg.norm(angles, axis=1)
med_bias = np.median(imu[imu[:,0]<3,1:], axis=0)
def predict(a,b):
    return np.column_stack([np.interp(b,imu[:,0],ax)-np.interp(a,imu[:,0],ax) for ax in integ.T])


result = {"stereo_steps":len(pairs),"min_inliers":int(pairs[:,10].min()),"median_inliers":float(np.median(pairs[:,10])),
          "gyro_initial_median_rad_s":med_bias.tolist(),"clock_model":"integrate between image time + delta"}
for clock,col in (("sdk",0),("backend",2)):
    a, b = pairs[:,col], pairs[:,col+1]
    selections = [("all", np.ones(len(a),bool)),("excited", norm>0.012),
                  ("early", (a<50)&(norm>0.006)),("late",(a>50)&(norm>0.012))]
    selections.extend((f"block{start}",(a>=start)&(a<start+5)) for start in range(0,70,5))
    for label,keep in selections:
        keep &= (b-a<args.step/30+0.07)&(b-a>args.step/30/2)&(a>0.8)&(b<imu[-1,0]-.2)&(pairs[:,10]>=50)
        # Exclude segments that would overlap a gyro stall at any searched offset.
        stalls = np.flatnonzero(np.diff(imu[:,0])>0.04)
        for k in stalls:
            keep &= ~((a-.2<imu[k+1,0])&(b+.2>imu[k,0]))
        if not keep.any():
            continue
        ak,bk,obs=a[keep],b[keep],angles[keep]
        dt=(bk-ak)[:,None]
        def score(delta):
            rate=(predict(ak+delta,bk+delta)-obs)/dt
            bias=np.median(rate,axis=0)
            return np.sqrt(np.mean(np.minimum(np.linalg.norm(rate-bias,axis=1),0.30)**2)), bias
        candidates=np.arange(-0.2,0.201,.001)
        best=float(candidates[np.argmin([score(delta)[0] for delta in candidates])])
        g = predict(ak+best,bk+best)/dt
        v = obs/dt
        result[f"{clock}_{label}"]={"n":int(keep.sum()),"delta_s":round(best,4),
              "clipped_rms_rate_before_rad_s":float(score(0)[0]),"clipped_rms_rate_after_rad_s":float(score(best)[0]),
              "clipped_rms_rate_at_fixed_calibration_rad_s":float(score(-.014 if clock=="backend" else -.050)[0]),
              "visual_angular_rate_rms_rad_s":np.sqrt(np.mean(np.sum((v-np.mean(v,axis=0))**2,axis=1))).item(),
              "offset_after_rad_s":score(best)[1].tolist(),
              "correlation_axes": np.corrcoef(g.T,v.T)[:3,3:].tolist()}

accel=np.array([[t-origin,*struct.unpack_from("<3d",payload,228)] for t,_,_,payload in frames("Accel_0")])
up=np.mean(accel[(accel[:,0]>=0)&(accel[:,0]<=2),1:],axis=0)
up/=np.linalg.norm(up)
forward=np.array([0.,0.,1.])-up*up[2]
forward/=np.linalg.norm(forward)
left=np.cross(up,forward)
level_from_start_camera=np.stack([forward,left,up])
world_from_camera=np.eye(3)
position=np.zeros(3)
trajectory=[[pairs[0,0]+origin,pairs[0,2]+origin-.014,pairs[0,0],0,0,0,0,0,0,0,0]]
gaps=[]
for row in pairs:
    gap=row[0]-trajectory[-1][2]
    if gap>1.e-4:
        gaps.append([trajectory[-1][2],row[0],gap])
    current_from_previous = Rotation.from_rotvec(-row[4:7]).as_matrix()
    world_from_camera = world_from_camera @ current_from_previous.T
    position = position - world_from_camera @ row[7:10]
    trajectory.append([row[1]+origin,row[3]+origin-.014,row[1],*position,*(level_from_start_camera@position),
                       row[10],max(0,gap)])
np.savetxt(root/(args.bag.stem+f"-stereo-vo-step{args.step}.csv"), trajectory, delimiter=",",
           header="sdk_stamp_epoch_s,corrected_stamp_epoch_s,seconds_since_first_gyro,optical_x_m,optical_y_m,optical_z_m,forward_m,left_m,up_m,stereo_pnp_inliers,unestimated_gap_before_interval_s",comments="")
result['time_reference_epoch_s']=origin
result['gravity_up_unit_start_camera']=up.tolist()
result['vo_start_camera_xyz_min_m']=np.min(np.array(trajectory)[:,3:6],axis=0).tolist()
result['vo_start_camera_xyz_max_m']=np.max(np.array(trajectory)[:,3:6],axis=0).tolist()
result['vo_start_camera_xyz_end_m']=position.tolist()
result['vo_level_forward_left_up_min_m']=np.min(np.array(trajectory)[:,6:9],axis=0).tolist()
result['vo_level_forward_left_up_max_m']=np.max(np.array(trajectory)[:,6:9],axis=0).tolist()
result['vo_level_forward_left_up_end_m']=(level_from_start_camera@position).tolist()
result['unestimated_intervals_sec_since_first_gyro']=gaps
outfile=root/(args.bag.stem+f"-alignment-step{args.step}.json")
outfile.write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(result))
