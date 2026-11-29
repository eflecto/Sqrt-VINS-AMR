"""Verify local 3D translation vector and angular increments against real stereo pairs."""
from pathlib import Path
import json
import numpy as np
from scipy.spatial.transform import Rotation, Slerp
from metrics import here, pairs, start, end, dt, usable, bins, origin


def check(file):
    lines = file.read_bytes().splitlines(keepends=True)
    incomplete = not lines[-1].endswith(b"\n") and b"\x00" in lines[-1]
    if incomplete:
        lines.pop()
    assert all(b"\x00" not in row for row in lines)
    data = np.genfromtxt(lines,delimiter=",",names=True)
    ros_entry = "stamp_ns" in data.dtype.names
    stamps = data["stamp_ns"] * 1.e-9 if ros_entry else data["stamp_s"]
    axes = ("x_m","y_m","z_m") if ros_entry else ("x","y","z")
    position = np.column_stack([data[k] for k in axes])
    assert np.isfinite(position).all() and np.all(np.diff(stamps)>0)
    quaternion = np.column_stack([data[k] for k in ("qx","qy","qz","qw")])
    assert np.isfinite(quaternion).all() and np.max(abs(np.linalg.norm(quaternion,axis=1)-1))<1.e-3
    imu_to_world = Rotation.from_quat(quaternion)
    ir_centre_in_imu = np.array([-0.00552000012249,0.00510000018403,0.0117399999872])
    camera = position + imu_to_world.apply(ir_centre_in_imu)
    slerp = Slerp(stamps - origin, imu_to_world)
    output = []
    for lo, hi in bins:
        j = np.clip(np.searchsorted(stamps,start),1,len(stamps)-1)
        k = np.clip(np.searchsorted(stamps,end),1,len(stamps)-1)
        ok = (usable & (start>=stamps[0]) & (end<=stamps[-1]) & (stamps[j]-stamps[j-1]<.125) &
              (stamps[k]-stamps[k-1]<.125) & (start-origin>=lo) & (end-origin<=hi))
        if ok.sum()<3:
            continue
        a, b = start[ok], end[ok]
        pa, pb = [np.column_stack([np.interp(ts,stamps,camera[:,i]) for i in range(3)]) for ts in (a,b)]
        Ra, Rb = [slerp(ts-origin) for ts in (a,b)]
        # solvePnP returns coordinates of the initial optical centre in the later camera.
        trans = Rb.inv().apply(pa-pb)
        trans_err = np.linalg.norm(trans - pairs[ok,7:10],axis=1)
        angle_err = np.rad2deg((Rotation.from_rotvec(pairs[ok,4:7]).inv() * Ra.inv() * Rb).magnitude())
        vec_rate = trans_err / dt[ok]
        scalar_rate_err = abs(np.linalg.norm(trans,axis=1)-np.linalg.norm(pairs[ok,7:10],axis=1))/dt[ok]
        output.append(dict(range_s=[lo,hi],n=int(ok.sum()),median_local_translation_vector_error_m=float(np.median(trans_err)),
                           median_translation_vector_rate_error_m_s=float(np.median(vec_rate)),
                           median_abs_speed_error_m_s=float(np.median(scalar_rate_err)),
                           p95_translation_vector_rate_error_m_s=float(np.percentile(vec_rate,95)),
                           median_angle_error_deg=float(np.median(angle_err)),p95_angle_error_deg=float(np.percentile(angle_err,95))))
    fast = np.linalg.norm(np.diff(position,axis=0),axis=1)/np.diff(stamps)
    return {"n":len(data),"first_s":float(stamps[0]-origin),"last_s":float(stamps[-1]-origin),
            "end_xyz_m":(position[-1]-position[0]).tolist(),"median_last_1s_speed_m_s":float(np.median(fast[stamps[1:]>stamps[-1]-1])),
            "discarded_incomplete_last_row":incomplete,"bins":output}


if __name__ == "__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser()
    parser.add_argument("source",type=Path,nargs="?",default=here/"orientation-full.csv")
    parser.add_argument("output",type=Path,nargs="?",default=here/"relative_pose_metrics.json")
    args=parser.parse_args()
    result = check(args.source)
    args.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    for r in result["bins"]:
        print(r["range_s"],r["n"],round(r["median_translation_vector_rate_error_m_s"],3),round(r["median_angle_error_deg"],3))
