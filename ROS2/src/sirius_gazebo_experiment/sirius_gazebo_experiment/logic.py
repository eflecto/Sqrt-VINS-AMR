"""Strict experiment configuration and unit conversions; no ROS dependency."""
import csv
import math
from sirius_control_experiment.model import Params


def settings(path):
    with open(path, newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["parameter", "value"]:
            raise ValueError("expected CSV header parameter,value")
        result = {}
        for row in reader:
            name, value = row["parameter"], row["value"]
            if None in row or not name or not value or name in result:
                raise ValueError("invalid or duplicate setting")
            result[name] = value
        return result


def control_settings(path):
    raw = settings(path)
    if set(raw) != set(vars(Params())):
        raise ValueError("ControlParams.csv must define the exact Params fields")
    return Params(**{k:float(v) for k,v in raw.items()})


def observer_settings(path):
    raw = settings(path)
    if set(raw) != {"mode","rate_hz","timeout_sec","imu_alpha"} or raw["mode"] != "zero_stub":
        raise ValueError("the only implemented observer is zero_stub")
    rate, timeout, alpha = (float(raw[k]) for k in ("rate_hz","timeout_sec","imu_alpha"))
    if not all(map(math.isfinite, (rate,timeout,alpha))) or not (0 < rate <= 200 and 0 < timeout <= 1 and 0 < alpha <= 1):
        raise ValueError("invalid rate, timeout or IMU filter coefficient")
    return rate,timeout,alpha


def bridge_twist(left, right, radius=.08, track=.50):
    return radius*(left+right)/2, radius*(right-left)/track


def sample_dt(now_ns, then_ns, maxage_sec):
    return then_ns > 0 and 0 <= now_ns-then_ns <= round(maxage_sec*1e9)


def image_rgb_rows(width, height, stride, encoding, data):
    line = width*3
    if encoding not in ("rgb8","bgr8") or width <= 0 or height <= 0 or stride < line or len(data) != stride*height:
        raise ValueError("expected a valid RGB8/BGR8 image")
    pix = bytes(data) if stride == line else b"".join(data[i*stride:i*stride+line] for i in range(height))
    if encoding == "bgr8":
        rgb = bytearray(len(pix))
        rgb[0::3], rgb[1::3], rgb[2::3] = pix[2::3], pix[1::3], pix[0::3]
        pix = bytes(rgb)
    return pix


def stereo_pair_metrics(left, right, tolerance_ns=2_000_000):
    """One-to-one monotonic match; measured input, not upstream sync policy."""
    a,b=sorted(set(left)),sorted(set(right))
    if not a or not b:
        return {"pairs":0,"pair_hz":0.,"pair_fraction":0.,"max_skew_ms":None,"tolerance_ms":tolerance_ns/1e6}
    lo=max(a[0],b[0])-tolerance_ns
    hi=min(a[-1],b[-1])+tolerance_ns
    a=[t for t in a if lo <= t <= hi]
    b=[t for t in b if lo <= t <= hi]
    i=j=0
    matches=[]
    while i<len(a) and j<len(b):
        diff=a[i]-b[j]
        if abs(diff)<=tolerance_ns:
            matches.append((min(a[i],b[j]),abs(diff)))
            i+=1
            j+=1
        elif diff<0:
            i+=1
        else:
            j+=1
    n=len(matches)
    hz=(n-1)*1e9/max(1,matches[-1][0]-matches[0][0]) if n>1 else 0.
    return {"pairs":n,"pair_hz":hz,"pair_fraction":n/max(1,len(a),len(b)),
            "max_skew_ms":max((p[1] for p in matches),default=0)/1e6 if n else None,
            "tolerance_ms":tolerance_ns/1e6}


def relative_to_start(xyz,yaw,origin,heading):
    """SE(2) alignment of VIO's arbitrary yaw/translation; preserve vertical delta."""
    dx,dy,dz=(a-b for a,b in zip(xyz,origin))
    c,s=math.cos(heading),math.sin(heading)
    dyaw=yaw-heading
    return (c*dx+s*dy,-s*dx+c*dy,dz,math.atan2(math.sin(dyaw),math.cos(dyaw)))


def route_distance(x,y,points):
    return min(segment_distance(x,y,*a[:2],*b[:2]) for a,b in zip(points,points[1:]))


def segment_distance(x,y,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay
    t=max(0.,min(1.,((x-ax)*dx+(y-ay)*dy)/(dx*dx+dy*dy)))
    return math.hypot(x-ax-t*dx,y-ay-t*dy)


def limit_wheel_slew(previous,desired,dt,rate):
    """Bound intra-run wheel changes; safety/goal commands bypass this helper."""
    if rate <= 0 or not 0 < dt <= .25:
        return desired
    limit=rate*dt
    return tuple(a+max(-limit,min(limit,b-a)) for a,b in zip(previous,desired))
