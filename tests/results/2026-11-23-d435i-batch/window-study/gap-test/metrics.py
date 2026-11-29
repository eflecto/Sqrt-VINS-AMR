"""Compare per-interval translation speeds with independently estimated stereo PnP magnitudes."""
import json
from pathlib import Path
import numpy as np

here = Path(__file__).resolve().parent
clockdir = here.parent.parent / "clocks"
pairs = np.load(next(clockdir.glob("*153258*step3.npz")))["pairs"]
origin = 1795437180.4685376
start = pairs[:,2] - .004
end = pairs[:,3] - .004
dt = end - start
# PnP translation is in the camera frame. Its Euclidean norm is frame invariant.
stereo = np.linalg.norm(pairs[:,7:10],axis=1) / dt
usable = (pairs[:,10] >= 20) & (dt>=0.04) & (dt<=0.30) & np.isfinite(stereo)
bins = [(5,17),(17,25),(25,40),(40,42),(42,47),(47,55),(55,85),(85,160),(160,240),(240,356)]


def metrics(file):
    d = np.genfromtxt(file,delimiter=",",names=True)
    t = d["stamp_s"]
    if len(t)<2:
        return {}
    xyz = np.column_stack([d[k] for k in ("x","y","z")])
    v = np.sqrt(sum(d[k]**2 for k in ("vx","vy","vz")))
    assert np.all(np.diff(t)>0)
    a = np.column_stack([np.interp(start,t,xyz[:,i]) for i in range(3)])
    b = np.column_stack([np.interp(end,t,xyz[:,i]) for i in range(3)])
    est = np.linalg.norm(b-a,axis=1)/dt
    j = np.clip(np.searchsorted(t,start),1,len(t)-1)
    k = np.clip(np.searchsorted(t,end),1,len(t)-1)
    close = (t[j]-t[j-1]<0.125) & (t[k]-t[k-1]<0.125)
    out = {"n":len(d),"t0":float(t[0]-origin),"t1":float(t[-1]-origin),"max_v":float(v.max()),"v_end":float(v[-1]),
           "end_xyz":(xyz[-1]-xyz[0]).tolist(),"bins":[]}
    for lo,hi in bins:
        ok = usable & (start>=t[0]) & (end<=t[-1]) & (start-origin>=lo) & (end-origin<=hi) & close
        if ok.sum()<3:
            continue
        err = abs(est[ok]-stereo[ok])
        out["bins"].append(dict(range_s=[lo,hi],n=int(ok.sum()),pnp_median=float(np.median(stereo[ok])),
                                vio_median=float(np.median(est[ok])),median_abs_speed_error=float(np.median(err)),
                                p95_abs_speed_error=float(np.percentile(err,95))))
    return out


if __name__=="__main__":
    result = {p.stem:metrics(p) for p in sorted(here.glob("*.csv")) if p.name != "orientation-full.csv"}
    (here/"metrics.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    for k,v in result.items():
        print(k,round(v["t1"],1),round(v["v_end"],3),[(b["range_s"],round(b["median_abs_speed_error"],3)) for b in v["bins"]])
