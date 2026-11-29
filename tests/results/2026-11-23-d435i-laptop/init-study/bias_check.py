"""Use independent stereo orientations to test startup gyro bias on the first 55 s."""
import json
import struct

import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
import keyframe_check as k


def imu(sensor):
    prefix = next(x[:-9] for x in k.topics if x.endswith("/metadata") and sensor in x)
    query = "select timestamp,data from messages where topic_id=? order by id"
    stamps = {}
    for s, raw in k.db.execute(query, (k.topics[prefix + "/metadata"],)):
        fields = dict(x.split("=", 1) for x in raw[8:].decode().strip("\0;").split(";"))
        if fields["timestamp_domain"] in ("System Time","Global Time"):
            stamps[s] = float(fields["timestamp"].replace(",",".")) / 1000 - k.t0
    offset = -192 if sensor == "Gyro_0" else -96
    return np.array([[stamps[s], *struct.unpack_from("<3d", raw, len(raw)+offset)]
                     for s, raw in k.db.execute(query, (k.topics[prefix + "/data"],)) if s in stamps])


times = [-1.6, 0, 5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55]
rotations = []
for t in times:
    key = k.nearest(t)
    if key == k.reference:
        rotations.append(np.eye(3))
    else:
        result = k.compare(k.reference, key, rotations=True)
        assert result["inliers"] > (30 if t < 0 else 100), (t, result.get("inliers"))
        rotations.append(np.array(result["rotation_B_to_A"]))
times = np.array([k.left[k.nearest(t)][0] - k.t0 for t in times])
gyro = imu("Gyro_0")


def gyro_increment(lo, hi, shift):
    t = gyro[:,0] - shift
    keep = np.flatnonzero((t > lo) & (t < hi))
    tt = np.r_[lo, t[keep], hi]
    w = np.column_stack([np.interp(tt, t, gyro[:,i]) for i in (1,2,3)])
    return (w[:-1] + w[1:]) * 0.5, np.diff(tt)


def integrated(samples, bias):
    w, dt = samples
    R = np.eye(3)
    for inc in Rotation.from_rotvec((w - bias) * dt[:,None]).as_matrix():
        R = R @ inc
    return R


def estimate(shift):
    increments = [gyro_increment(a,b,shift) for a,b in zip(times,times[1:])]
    targets = [a.T @ b for a,b in zip(rotations,rotations[1:])]
    first = range(1,7)
    second = range(7,len(targets))
    def fit(indices):
        def resid(x):
            return np.concatenate([Rotation.from_matrix(targets[i].T @ integrated(increments[i],x)).as_rotvec() for i in indices])
        return least_squares(resid, np.zeros(3), ftol=1e-12, xtol=1e-12).x
    all_bias = fit(range(1,len(targets)))
    early,late = fit(first),fit(second)
    original = np.genfromtxt(k.here.parent/"noise-study/base/trajectory.csv", delimiter=",",names=True)[0]
    initial = np.array([original[key] for key in ("bgx","bgy","bgz")])
    # Net rotational error over the first 55 seconds including observed camera rotations.
    long = gyro_increment(times[1], times[-1], shift)
    def net(b):
        return np.rad2deg(Rotation.from_matrix(rotations[-1].T @ integrated(long,b)).magnitude())
    holdout = gyro_increment(times[7],times[-1],shift)
    holdout_target = rotations[7].T @ rotations[-1]
    def test(b):
        return np.rad2deg(Rotation.from_matrix(holdout_target.T @ integrated(holdout,b)).magnitude())
    fixed = {}
    if (k.here/"fixed.jsonl").exists():
        for line in (k.here/"fixed.jsonl").read_text().splitlines():
            row = json.loads(line)
            fixed[row["label"]] = float(test(np.asarray(row["bias_g_initial"])))
    return dict(camera_to_imu_shift_s=shift,initial=initial.tolist(),first_30s_fit=early.tolist(),
                last_25s_fit=late.tolist(),all_fit=all_bias.tolist(),
                net_rotation_error_deg_startup=float(net(initial)),
                net_rotation_error_deg_first30_fit=float(net(early)),
                net_rotation_error_deg_all_fit=float(net(all_bias)),
                holdout_30_55_s_error_deg_startup=float(test(initial)),
                holdout_30_55_s_error_deg_first30_fit=float(test(early)),
                holdout_30_55_s_error_deg_fixed_windows=fixed)


res = [estimate(s) for s in (0,-0.06,0.06)]
(k.here/"bias_check.json").write_text(json.dumps(res,indent=2)+"\n", encoding="utf-8")
print(json.dumps(res[0],indent=2))
