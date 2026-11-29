"""Fit camera poses to observed local stereo transformations, separately for each connected component."""
import argparse
from collections import deque
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.ndimage import median_filter
from scipy.sparse import coo_matrix,diags
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve
from scipy.spatial.transform import Rotation


root=Path(__file__).resolve().parent
ap=argparse.ArgumentParser()
ap.add_argument("record")
cfg=ap.parse_args()
name=cfg.record
online=np.genfromtxt(root/(name+"-online.csv"),delimiter=",",names=True,dtype=None,encoding="utf8")
offline=np.load(root.parent/"clocks"/(name+"-rotations-step3.npz"))["pairs"]
meta=json.loads((root.parent/"clocks"/(name+"-alignment-step3.json")).read_text())
offset_ms=json.loads((root.parent/name/"clock.json").read_text())["offset_ms"]
ur=np.genfromtxt(root/(name+"-accel.csv"),delimiter=",",names=True)
acc=np.column_stack([ur[c] for c in ("ax","ay","az")])
gravity_smoothed=median_filter(acc,size=(17,1),mode="nearest")
def ground_level(t):
    mask=np.abs(ur["epoch_s"]-t)<.45
    group=acc[mask] if mask.any() else acc[[abs(ur["epoch_s"]-t).argmin()]]
    z=np.median(group,axis=0);z/=np.linalg.norm(z)
    x=np.array([0.,0.,1.])-z*z[2]
    if np.linalg.norm(x)<.1:
        x=np.array([0.,-1.,0.])+z*z[1]
    x/=np.linalg.norm(x)
    return np.stack([x,np.cross(z,x),z])


# Keys are driver backend timestamps in integer milliseconds; neither source
# uses these offsets for its image-only geometry. The prior online tool used
# backend-14 ms. Here we restore backend and use the batch-specific -4 ms.
edges=[]
online_counts={}
for seg in np.unique(online["segment"]):
    d=online[(online["segment"]==seg)&np.isfinite(online["optical_z_m"])]
    if not len(d):
        continue
    t=np.rint(d["stamp_s"]*1000).astype("int64")+14
    xyz=np.column_stack([d[c] for c in ("optical_x_m","optical_y_m","optical_z_m")])
    R=Rotation.from_quat(np.column_stack([d[c] for c in ("qx","qy","qz","qw")])).as_matrix()
    for k in range(1,len(d)):
        edges.append((t[k-1],t[k],R[k-1].T@R[k],R[k-1].T@(xyz[k]-xyz[k-1]),
                      int(d["inliers"][k]),"online"))
    online_counts[str(seg)]=len(d)
for row in offline:
    inliers=int(row[10])
    if inliers<12 or inliers<.4*row[11]:
        continue
    a,b=np.rint(row[2:4]*1000).astype("int64")
    R=Rotation.from_rotvec(row[4:7]).as_matrix()
    edges.append((a,b,R,-R@row[7:10],inliers,"step3"))
if name=="d435i-20261123-153258-554030":
    for path in [root/"event-graph-edges.json",root/"wide-graph-edges.json"]:
        if path.exists():
            for item in json.loads(path.read_text()):
                a,b=(round(item[k]*1000)-offset_ms for k in ("stamp_a_s","stamp_b_s"))
                edges.append((a,b,np.array(item["T_a_b_rotation"]),np.array(item["T_a_b_translation_m"]),
                              item["unique_locations"],"endpoint_match"))
all_times=np.unique([(e[0],e[1]) for e in edges])
i=np.searchsorted(all_times,[e[0] for e in edges]); j=np.searchsorted(all_times,[e[1] for e in edges])
edge_R=np.stack([e[2] for e in edges]);edge_t=np.stack([e[3] for e in edges])
inliers=np.array([e[4] for e in edges])
weights=np.clip(inliers/70.,.12,1.)
N=len(all_times)
adj=coo_matrix((np.ones(len(i)),(i,j)),shape=(N,N)).tocsr()
nc,labels=connected_components(adj,directed=False)
out=[];stats=[];traces={}
for component in range(nc):
    nodes=np.flatnonzero(labels==component)
    ids=np.flatnonzero(labels[i]==component)
    a=np.searchsorted(nodes,i[ids]);b=np.searchsorted(nodes,j[ids])
    R0=edge_R[ids];p0=edge_t[ids];w=weights[ids]
    n=len(nodes);ne=len(ids)
    links=[[] for _ in range(n)]
    for k,(u,v) in enumerate(zip(a,b)):
        links[u].append((v,k,False));links[v].append((u,k,True))
    rotation=np.tile(np.eye(3),(n,1,1))
    queue=deque([0]);seen={0}
    while queue:
        u=queue.popleft()
        for v,k,reverse in links[u]:
            if v not in seen:
                seen.add(v);queue.append(v)
                rotation[v]=rotation[u]@(R0[k].T if reverse else R0[k])
    M=coo_matrix((np.r_[-np.ones(ne),np.ones(ne)],(np.tile(np.arange(ne),2),np.r_[a,b])),shape=(ne,n)).tocsr()[:,1:]
    def solve(vals,ws):
        lhs=M.T@diags(ws)
        return np.vstack((np.zeros((1,3)),spsolve((lhs@M).tocsc(),lhs@vals)))
    for _ in range(4):
        residual=Rotation.from_matrix(rotation[a]@R0@rotation[b].transpose(0,2,1)).as_rotvec()
        rw=w/np.maximum(1.,np.linalg.norm(residual,axis=1)/np.deg2rad(1.5))
        correction=solve(residual,rw)
        rotation=Rotation.from_rotvec(correction).as_matrix()@rotation
        if np.max(np.abs(correction))<1.e-6:
            break
    deltas=np.einsum("nij,nj->ni",rotation[a],p0)
    pos=solve(deltas,w)
    for _ in range(2):
        residual=np.linalg.norm(pos[b]-pos[a]-deltas,axis=1)
        pos=solve(deltas,w/np.maximum(1.,residual/.03))
    ticks=(all_times[nodes]+offset_ms)*.001
    time=ticks-meta["time_reference_epoch_s"]
    measured_intervals=[]
    for k in ids:
        s0,s1=(edges[k][j]+offset_ms for j in (0,1))
        if edges[k][5]=="endpoint_match" or s1-s0>350:
            continue
        measured_intervals.append((s0,s1))
    blocks=[]
    for s0,s1 in sorted(measured_intervals):
        if blocks and s0<=blocks[-1][1]:
            blocks[-1][1]=max(blocks[-1][1],s1)
        else:
            blocks.append([s0,s1])
    covered=np.zeros(len(time),dtype=bool)
    for s0,s1 in blocks:
        covered[1:]|=(all_times[nodes[:-1]]+offset_ms>=s0)&(all_times[nodes[1:]]+offset_ms<=s1)
    basis=ground_level(ticks[0])
    leveled=pos@basis.T
    accel_dir=np.column_stack([np.interp(ticks,ur["epoch_s"],gravity_smoothed[:,k]) for k in range(3)])
    magnitude=np.linalg.norm(accel_dir,axis=1)
    accel_dir/=magnitude[:,None]
    gravity_predicted=np.einsum("nji,j->ni",rotation,basis[2])
    tilt=np.degrees(np.arccos(np.clip(np.sum(accel_dir*gravity_predicted,axis=1),-1,1)))
    near_gravity=np.abs(magnitude-9.81)<.35
    for k,t in enumerate(time):
        out.append([component,t,ticks[k],*leveled[k],int(not covered[k] and k>0)])
    plotted=np.insert(leveled,np.flatnonzero(~covered[1:])+1,np.nan,axis=0)
    traces[component]=(time,plotted)
    stats.append({"id":component,"n_poses":n,"start_s":time[0],"end_s":time[-1],
                  "duration_s":time[-1]-time[0],"n_edges_step3":sum(edges[k][5]=="step3" for k in ids),
                  "n_edges_online":sum(edges[k][5]=="online" for k in ids),
                  "n_endpoint_matches":sum(edges[k][5]=="endpoint_match" for k in ids),
                  "local_path_length_observed_steps_m":np.linalg.norm(np.diff(pos,axis=0),axis=1)[covered[1:]].sum(),
                  "observed_coverage_s":sum((y-x)*.001 for x,y in blocks),
                  "observed_time_blocks_s":[[x*.001-meta["time_reference_epoch_s"],y*.001-meta["time_reference_epoch_s"]] for x,y in blocks],
                  "radius_from_origin_m":np.linalg.norm(pos,axis=1).max(),"end_forward_left_up_m":leveled[-1].tolist(),
                  "fit_edge_error_p95_m":np.percentile(np.linalg.norm(pos[b]-pos[a]-deltas,axis=1),95),
                  "tilt_vs_local_specific_force_p95_deg":float(np.percentile(tilt[near_gravity],95)) if near_gravity.any() else None})
stats.sort(key=lambda s:s["start_s"])
summary={"record":name,"raw_stereo_pairs":len(online),"frontend_valid_poses":int(np.isfinite(online["optical_z_m"]).sum()),
         "frontend_segments":online_counts,"additional_step3_edges":int(sum(e[5]=="step3" for e in edges)),
         "n_components":nc,"components":stats,"sum_covered_time_within_components_s":sum(s["observed_coverage_s"] for s in stats)}
base=root/(name+"-two-stereo-estimates")
base.with_suffix(".json").write_text(json.dumps(summary,indent=2),encoding="utf8")
np.savetxt(base.with_suffix(".csv"),out,delimiter=",",comments="",
           header="component,seconds_since_first_gyro,batch_corrected_epoch_s,forward_local_m,left_local_m,up_local_m,gap_before",fmt="%.9f")
selected=sorted(sorted(stats,key=lambda s:-s["duration_s"])[:4],key=lambda s:s["start_s"])
fig=plt.figure(figsize=(5+1.7*len(selected),6.5),layout="constrained");gs=fig.add_gridspec(2,len(selected),height_ratios=[3,1])
for k,s in enumerate(selected):
    ax=fig.add_subplot(gs[0,k])
    ts,ps=traces[s["id"]]
    ax.plot(ps[:,0],ps[:,1],lw=1.2,color=plt.get_cmap("tab10")(k));ax.scatter([0],[0],c="black",s=18)
    ax.scatter([ps[-1,0]],[ps[-1,1]],c="black",marker="x",s=25)
    ax.set_title(f'{s["start_s"]:.1f}–{s["end_s"]:.1f} с')
    ax.set(xlabel="Вперёд, м",ylabel="Влево, м");ax.set_aspect("equal",adjustable="datalim");ax.grid(alpha=.25)
ax=fig.add_subplot(gs[1,:]);cs={s["id"]:plt.get_cmap("tab10")(k) for k,s in enumerate(selected)}
for s in stats:
    for x,y in s["observed_time_blocks_s"]:
        ax.barh(0,y-x,left=x,height=.3,color=cs.get(s["id"],"#c4ced2"))
ax.set(yticks=[],xlabel="Время от первого гироскопа, с",title=f"{nc} отдельных систем координат; белые интервалы не соединены")
fig.suptitle(name[15:17]+":"+name[17:19]+":"+name[19:21]+"   Измеренные стереотраектории · наиболее длинные участки")
fig.savefig(base.with_suffix(".png"),dpi=160,bbox_inches="tight",pad_inches=.15);plt.close(fig)
print(json.dumps({k:summary[k] for k in ("n_components","raw_stereo_pairs","frontend_valid_poses","frontend_segments")}))
print([(round(s["start_s"],1),round(s["end_s"],1),round(s["radius_from_origin_m"],1)) for s in selected])
