"""Compare fixed static and Hong dynamic initialization on exactly the common stereo intervals."""
import json
from pathlib import Path
import numpy as np

here = Path(__file__).resolve().parent
root = here.parents[2]
stem = "d435i-20261123-154128-020646"
reference = json.loads((here.parent/"metrics.json").read_text(encoding="utf8"))
origin = reference["time_reference_epoch_s"]
pairs = np.load(root/"clocks"/(stem+"-rotations-step3.npz"))["pairs"]
shift = json.loads((root/stem/"clock.json").read_text())["offset_ms"]/1000
a,b = (pairs[:,2:4] - origin + shift).T
dt = b-a
ref_dist = np.linalg.norm(pairs[:,7:10],axis=1)


def load(path):
    rows=np.genfromtxt(path,delimiter=",",names=True)
    assert all(np.isfinite(rows[k]).all() for k in rows.dtype.names)
    t=rows["stamp_s"]-origin
    assert np.all(np.diff(t)>0)
    p=np.column_stack([rows[k] for k in "xyz"]);p-=p[0].copy()
    forward=np.stack([np.interp(b,t,col)-np.interp(a,t,col) for col in p.T],axis=1)
    i=np.clip(np.searchsorted(t,a,side="right")-1,0,len(t)-2)
    j=np.clip(np.searchsorted(t,b,side="left"),1,len(t)-1)
    g=np.r_[0,np.cumsum(np.diff(t)>.125)]
    valid=(pairs[:,10]>=20)&(dt>=.04)&(dt<=.30)&(a>=t[0])&(b<=t[-1])&(g[i]==g[j])
    return rows,t,p,np.linalg.norm(forward,axis=1),valid


static=load(here/"state.csv")
dynamic=load(here.parent/"saturation/state.csv")
common=static[-1]&dynamic[-1]
result={}
for label,(rows,t,p,ds,valid) in [("static",static),("dynamic",dynamic)]:
    steps=np.diff(p,axis=0)
    speed=np.linalg.norm(np.column_stack([rows[n] for n in ("vx","vy","vz")]),axis=1)
    early=t<=26.035
    r=dict(poses=len(t),start_s=float(t[0]),last_s=float(t[-1]),span_s=float(t[-1]-t[0]),
           end_xyz_m=p[-1].tolist(),path_m=float(np.linalg.norm(steps,axis=1).sum()),
           displacement_m=float(np.linalg.norm(p[-1])),max_speed_m_s=float(speed.max()),
           z_range_m=[float(p[:,2].min()),float(p[:,2].max())],
           max_quiet_position_m=float(np.linalg.norm(p[early],axis=1).max()) if early.any() else None,
           max_quiet_abs_z_m=float(np.max(abs(p[early,2]))) if early.any() else None,
           selected_pts_own=int(valid.sum()),own_stereo_duration_s=float(dt[valid].sum()),
           baseline_height_intervals=[])
    for mask,tag in [(common,"common"),(valid,"own")]:
        err=abs(ds[mask]-ref_dist[mask])/dt[mask]
        r[tag]=dict(intervals=int(mask.sum()),time_s=float(dt[mask].sum()),pnp_m=float(ref_dist[mask].sum()),
                    vio_m=float(ds[mask].sum()),median_speed_error_m_s=float(np.median(err)),
                    p95_speed_error_m_s=float(np.percentile(err,95)))
    for item in reference["local_height_comparisons"]:
        times=[item["start_s"],item["end_s"]]
        r["baseline_height_intervals"].append(dict(t=times,stereo_z_m=item["stereo_local_delta_z_m"],
                                                   vio_z_m=float(np.diff(np.interp(times,t,p[:,2])).item())))
    result[label]=r

# The two initializations may choose different horizontal headings. Estimate a
# rotation about gravity on the early common segment; keep the metric scale.
ts,ps=static[1:3]
td,pd=dynamic[1:3]
sample=np.arange(np.ceil(max(ts[0],td[0])),np.floor(min(ts[-1],td[-1]))+1)
def sample_positions(t,p):
    v=np.column_stack([np.interp(sample,t,col) for col in p.T])
    return v-v[0]
xs=sample_positions(ts,ps);xd=sample_positions(td,pd)
fit=sample<=sample[0]+45.
A=xs[fit,:2];B=xd[fit,:2]
yaw=float(np.arctan2(np.sum(A[:,0]*B[:,1]-A[:,1]*B[:,0]),np.sum(A*B)))
turn=np.array([[np.cos(yaw),-np.sin(yaw)],[np.sin(yaw),np.cos(yaw)]])
xs[:,:2]=xs[:,:2]@turn.T
difference=np.linalg.norm(xs-xd,axis=1)
result["between_estimates"]=dict(common_first_s=float(sample[0]),common_last_s=float(sample[-1]),
    yaw_fit_interval_s=[float(sample[0]),float(sample[fit][-1])],yaw_static_to_dynamic_deg=float(np.degrees(yaw)),
    end_separation_m=float(difference[-1]),median_separation_m=float(np.median(difference)),
    end_vertical_difference_m=float(xs[-1,2]-xd[-1,2]))
(here/"comparison.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
print(json.dumps(result,indent=2))
