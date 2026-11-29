"""Direct stereo-PnP at selected capture times, independently of the VIO estimate."""
import json
import sqlite3
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np


here = Path(__file__).resolve().parent
capture = next((Path.home() / "Videos/Sirius").glob("*133234*.db3"))
db = sqlite3.connect(capture.as_uri() + "?mode=ro", uri=True)
topics = dict(db.execute("select name,id from topics"))
f, cx, cy, baseline = 384.845703125, 315.533721924, 242.486587524, 0.050334405154
K = np.array([[f, 0, cx], [0, f, cy], [0, 0, 1]], dtype=np.float64)
up = np.array([-0.0369199167686, -0.9986715754103, 0.0359444601204])
cv2.setNumThreads(2)
cv2.setRNGSeed(103)
sift = cv2.SIFT_create(nfeatures=2400)
knn = cv2.BFMatcher(cv2.NORM_L2)
lk = dict(winSize=(21, 21), maxLevel=3, criteria=(3, 36, 0.01))


def frame_index(stream):
    prefix = next(x[:-9] for x in topics if x.endswith("/image/metadata") and stream in x)
    query = "select timestamp,data from messages where topic_id=? order by id"
    stamps = {}
    for storage_stamp, raw in db.execute(query, (topics[prefix + "/metadata"],)):
        fields = dict(x.split("=", 1) for x in raw[8:].decode().strip("\0;").split(";"))
        stamps[storage_stamp] = (int(fields["Frame number"]), float(fields["timestamp"].replace(",", ".")) / 1000)
    query = "select id,timestamp from messages where topic_id=? order by id"
    return {stamps[t][0]: (stamps[t][1], i) for i, t in db.execute(query, (topics[prefix + "/data"],))}


def raw_image(row):
    raw = db.execute("select data from messages where id=?", (row,)).fetchone()[0]
    assert len(raw) == 640 * 480 + 56
    return np.frombuffer(raw, dtype=np.uint8, offset=56).reshape(480, 640)


left, right = frame_index("Infrared_1"), frame_index("Infrared_2")
assert left.keys() == right.keys()
t0 = 1795429958.195722


@lru_cache(None)
def prepare(key):
    stamp, row = left[key]
    assert stamp == right[key][0]
    im, ir = raw_image(row), raw_image(right[key][1])
    kp, desc = sift.detectAndCompute(im, None)
    xy = np.array([p.pt for p in kp], dtype=np.float32)
    pts = xy.reshape(-1, 1, 2)
    rr, st1, _ = cv2.calcOpticalFlowPyrLK(im, ir, pts, None, **lk)
    ll, st2, _ = cv2.calcOpticalFlowPyrLK(ir, im, rr, None, **lk)
    d = xy[:, 0] - rr[:, 0, 0]
    good = ((st1[:, 0] == 1) & (st2[:, 0] == 1) &
            (np.linalg.norm(ll[:, 0] - xy, axis=1) < 0.45) &
            (abs(xy[:, 1] - rr[:, 0, 1]) < 0.65) & (d > 1.5) & (d < 100))
    ok = np.flatnonzero(good)
    xy = xy[ok]
    z = f * baseline / d[ok]
    xyz = np.column_stack(((xy[:, 0] - cx) * z / f, (xy[:, 1] - cy) * z / f, z))
    return xy, xyz, desc[ok]


def pnp(xyz, xy):
    ok, r, t, inl = cv2.solvePnPRansac(
        xyz, xy, K, None, iterationsCount=1000, reprojectionError=2.0,
        confidence=0.999, flags=cv2.SOLVEPNP_EPNP)
    if not ok or len(inl) < 8:
        return None
    ind = inl[:, 0]
    r, t = cv2.solvePnPRefineLM(xyz[ind], xy[ind], K, None, r, t)
    R = cv2.Rodrigues(r)[0]
    repro = cv2.projectPoints(xyz, r, t, K, None)[0][:, 0]
    return R, t[:, 0], np.linalg.norm(repro - xy, axis=1) < 2.0


def compare(a, b, rotations=False):
    xa, pa, da = prepare(a)
    xb, pb, dd = prepare(b)
    ratio = 0.75
    ab = [m for m, n in knn.knnMatch(da, dd, k=2) if m.distance < n.distance * ratio]
    ba = {m.queryIdx: m.trainIdx for m, n in knn.knnMatch(dd, da, k=2) if m.distance < n.distance * ratio}
    matches = [(m.queryIdx, m.trainIdx) for m in ab if ba.get(m.trainIdx) == m.queryIdx]
    out = dict(a=a, b=b, t0=left[a][0]-t0, t1=left[b][0]-t0, matches=len(matches))
    if len(matches) < 10:
        return out
    ia, ib = np.array(matches).T
    src, dst = pnp(pa[ia], xb[ib]), pnp(pb[ib], xa[ia])
    if src is None or dst is None:
        return out
    R, t, good = src
    S, u, back = dst
    inside = good & back
    pos = -R.T @ t
    turning = np.linalg.norm(cv2.Rodrigues(R)[0]) * 180 / np.pi
    out.update(inliers=int(inside.sum()), translation_m=pos.tolist(),
               norm_m=float(np.linalg.norm(pos)), projected_height_m=float(pos @ up) if a == reference else None,
               rotation_deg=float(turning), inverse_agreement_m=float(np.linalg.norm(pos - u)))
    if rotations:
        out["rotation_B_to_A"] = R.T.tolist()
    if inside.sum() >= 3:
        ii = np.flatnonzero(inside)
        repro = cv2.projectPoints(pa[ia[ii]], cv2.Rodrigues(R)[0], t, K, None)[0][:, 0]
        out["median_reprojection_px"] = float(np.median(np.linalg.norm(repro-xb[ib[ii]],axis=1)))
        out["tracked_area_fraction"] = float(cv2.contourArea(cv2.convexHull(xb[ib[ii]])) / (640 * 480))
    return out


def nearest(t):
    return min(left, key=lambda i: abs(left[i][0] - (t0 + t)))


reference = nearest(0)
tests = [(reference, nearest(t)) for t in (5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 58, 60, 62, 64, 66, 67.6)]
tests += [(nearest(t), nearest(67.6)) for t in (-1.5, -0.5, 0.5, 2, 4)]
if __name__ == "__main__":
    out = [compare(a, b) for a, b in tests]
    (here / "keyframe_check.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    for row in out:
        print(*(round(v, 3) if isinstance(v, float) else v for v in
                [row["t0"], row["t1"], row["matches"], row.get("inliers"), row.get("norm_m"),
                 row.get("projected_height_m"), row.get("inverse_agreement_m"), row.get("tracked_area_fraction")]))
