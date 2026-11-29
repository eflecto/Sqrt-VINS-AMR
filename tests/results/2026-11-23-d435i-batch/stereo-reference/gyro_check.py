"""Evaluate independent IMU relative rotations without adding IMU position factors to the graph."""
from pathlib import Path
import json

import numpy as np
from scipy.spatial.transform import Rotation,Slerp


root=Path(__file__).resolve().parent
raw=np.fromfile(root/"gyro.bin",dtype="<f8").reshape(-1,4)
t=raw[:,0]
meta=json.loads(next((root.parent/"clocks").glob("*153258*alignment*json")).read_text())
bias=np.array(meta["backend_all"]["offset_after_rad_s"])
delta=np.diff(t)
step=Rotation.from_rotvec((.5*(raw[:-1,1:]+raw[1:,1:])-bias)*delta[:,None]).as_quat()
q=np.empty((len(t),4));q[0]=[0.,0.,0.,1.]
for i,(x,y,z,w) in enumerate(step):
    a,b,c,d=q[i]
    q[i+1]=[d*x+a*w+b*z-c*y,d*y-a*z+b*w+c*x,d*z+a*y-b*x+c*w,d*w-a*x-b*y-c*z]
slerp=Slerp(t,Rotation.from_quat(q))
event=min(json.loads((root/"event-validated.json").read_text()),key=lambda v:abs(v["t_a_s"]-244)+abs(v["t_b_s"]-251))
accel=np.genfromtxt(next(root.glob("*153258*accel.csv")),delimiter=",",names=True)
acc=np.column_stack([accel[k] for k in ("ax","ay","az")]);p=np.array(event["T_a_b_translation_m"])
decomposition=[]
for sec in (277,282,290,295):
    stamp=meta["time_reference_epoch_s"]+sec
    vals=acc[np.abs(accel["epoch_s"]-stamp)<.5];up=np.median(vals,axis=0);up/=np.linalg.norm(up)
    normal_at_reference=(slerp(event["stamp_a_s"]).inv()*slerp(stamp)).apply(up)
    z=float(p@normal_at_reference)
    decomposition.append({"gravity_window_center_s":sec,"acceleration_scatter_m_s2":np.linalg.norm(vals.std(axis=0)),
                          "vertical_displacement_m":z,"horizontal_displacement_m":np.sqrt(p@p-z*z)})
(root/"event-gravity-check.json").write_text(json.dumps(decomposition,indent=2),encoding="utf8")
for prefix in ("event","wide"):
    path=root/(prefix+"-graph-edges.json")
    if not path.exists():
        continue
    accepted=[]
    for m in json.loads(path.read_text()):
        a=m["stamp_a_s"];b=m["stamp_b_s"]
        if a<t[0] or b>t[-1]:
            continue
        i=max(0,np.searchsorted(t,a)-1);j=min(len(delta),np.searchsorted(t,b))
        mx=float(delta[i:j].max())
        G=slerp(a).inv()*slerp(b)
        V=Rotation.from_matrix(m["T_a_b_rotation"])
        angle=float(np.degrees((G.inv()*V).magnitude()))
        accepted.append({"t_a":m["t_a_s"],"t_b":m["t_b_s"],"gyro_max_gap_s":mx,
                         "stereo_vs_gyro_angle_deg":angle,"gyro_rotation_deg":float(np.degrees(G.magnitude())),
                         "n_distinct_visual_points":m["unique_locations"]})
    (root/(prefix+"-gyro-validation.json")).write_text(json.dumps(accepted,indent=2),encoding="utf8")
    good=[r["stereo_vs_gyro_angle_deg"] for r in accepted if r["gyro_max_gap_s"]<.03]
    print(prefix,"usable:",len(good),"of",len(accepted),"percentiles:",np.percentile(good,[0,50,95,100]) if good else [])
