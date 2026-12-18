"""Planar path following. No ROS, serial, or hardware dependencies."""
from dataclasses import dataclass
import csv
from math import atan, atan2, cos, hypot, isfinite, pi, sin, sqrt


@dataclass(frozen=True)
class Params:
    radius: float = 0.08
    track: float = 0.50
    wheel_limit: float = 37.5  # model rad/s, NOT a firmware unit
    gain: float = 15.0
    mu: float = 0.8
    band: float = 0.06
    goal_m: float = 0.04

    def __post_init__(self):
        if not all(isfinite(v) and v > 0 for v in vars(self).values()):
            raise ValueError("parameters must be positive and finite")


@dataclass(frozen=True)
class Command:
    right: float = 0.
    left: float = 0.
    status: str = "hold"


def recent(now, stamp, age=0.25):
    return all(map(isfinite, (now, stamp, age))) and 0 <= now - stamp <= age


def wheel_law(error_yaw, z, curvature, speed, slip=(0., 0., 0.), d_alpha=0., p=Params()):
    """slip = (lateral angle, right and left longitudinal ratios)."""
    alpha, sr, sl = slip
    if not all(map(isfinite, (error_yaw, z, curvature, speed, *slip, d_alpha))):
        return Command(status="nonfinite")
    if not (0 <= sr < .95 and 0 <= sl < .95 and abs(alpha) < pi / 2):
        return Command(status="invalid_slip")
    if speed <= 0:
        return Command(status="stop")
    error = atan2(sin(error_yaw), cos(error_yaw))
    theta = pi / 2 + error - alpha
    den = sin(theta)
    if abs(den) < 1e-5:
        return Command(status="singular_heading")
    s = error - alpha - p.mu * atan(z)
    sw = (1. if s > 0 else -1.) if abs(s) > p.band/2 else s/(p.band-abs(s))
    turn = p.gain * sw - p.track / p.radius * d_alpha
    common = 2*cos(alpha)/(p.track * den)
    correction = p.mu * cos(theta)/(den*(1+z*z))
    feed = p.track/p.radius*speed
    r = (turn + feed*(curvature+(1-curvature*z)*(common-correction))) / (2*(1-sr))
    l = (-turn + feed*(-curvature+(1-curvature*z)*(common+correction))) / (2*(1-sl))
    if not all(map(isfinite, (r, l))):
        return Command(status="overflow")
    scale = max(1., abs(r)/p.wheel_limit, abs(l)/p.wheel_limit)
    return Command(r/scale, l/scale, "tracking")


class Route:
    """Short, non-self-intersecting open polyline; v and curvature per segment."""
    def __init__(self, rows, p=Params()):
        self.points = tuple(tuple(map(float, row)) for row in rows)
        self.i, self.done, self.p = 0, False, p
        if len(self.points) < 2 or not all(len(t) == 4 and
                all(map(isfinite, t)) and t[3] >= 0 for t in self.points):
            raise ValueError("need >=2 finite (x,y,k,v>=0) waypoints")
        if any(hypot(b[0]-a[0], b[1]-a[1]) < 1e-6 for a,b in zip(self.points,self.points[1:])):
            raise ValueError("repeated waypoint")

    @classmethod
    def from_csv(cls, filename):
        with open(filename, newline="", encoding="utf-8") as stream:
            return cls([(r["x_m"],r["y_m"],r["curvature_1_m"],r["v_m_s"])
                        for r in csv.DictReader(stream)])

    def command(self, pose, slip=(0.,0.,0.)):
        x,y,yaw = pose
        if not all(map(isfinite, pose)):
            return Command(status="invalid_pose")
        if self.done:
            return Command(status="goal")
        while True:
            a,b = self.points[self.i:self.i+2]
            dx,dy = b[0]-a[0], b[1]-a[1]
            length = hypot(dx,dy)
            along = ((x-a[0])*dx+(y-a[1])*dy)/length
            z = ((y-a[1])*dx-(x-a[0])*dy)/length
            if self.i == len(self.points)-2:
                if hypot(x-b[0],y-b[1]) <= self.p.goal_m:
                    self.done = True
                    return Command(status="goal")
                if along >= length:
                    return Command(status="past_goal")
                break
            if along < length and hypot(x-b[0],y-b[1]) > self.p.goal_m:
                break
            self.i += 1
        return wheel_law(atan2(dy,dx)-yaw,z,a[2],a[3],slip,p=self.p)


def propagate(pose, cmd, dt, p=Params()):
    """Forward midpoint integration, no slip; left-positive yaw (REP-103)."""
    x,y,yaw = pose
    if not all(map(isfinite, (*pose, dt, cmd.right, cmd.left))) or not 0 < dt <= .2:
        raise ValueError("invalid plant input")
    v = p.radius*(cmd.right+cmd.left)/2
    dyaw = dt*p.radius*(cmd.right-cmd.left)/p.track
    return x+dt*v*cos(yaw+dyaw/2), y+dt*v*sin(yaw+dyaw/2), yaw+dyaw


def qmul(a,b):
    x,y,z,w = a; u,v,s,t = b
    return (w*u+x*t+y*s-z*v, w*v-x*s+y*t+z*u,
            w*s+x*v-y*u+z*t, w*t-x*u-y*v-z*s)


def normalized(q):
    if len(q) != 4 or not all(map(isfinite,q)):
        raise ValueError("invalid quaternion")
    n = sqrt(sum(t*t for t in q))
    if not .99 <= n <= 1.01:
        raise ValueError("not a unit quaternion")
    return tuple(t/n for t in q)


def compose_base(pos, q, t_imu_base, q_imu_base):
    """T_world_base = T_world_imu @ T_imu_base (metres, xyzw)."""
    if not all(map(isfinite, (*pos,*t_imu_base))):
        raise ValueError("nonfinite transform")
    q = normalized(q)
    v = qmul(qmul(q, (*t_imu_base,0.)),(-q[0],-q[1],-q[2],q[3]))
    return tuple(a+b for a,b in zip(pos,v)), normalized(qmul(q,normalized(q_imu_base)))


def firmware_channels(cmd, full_scale_rpm):
    """Return L/R normalized firmware targets, not measured RPM or odometry."""
    if not all(map(isfinite,(full_scale_rpm,cmd.left,cmd.right))) or full_scale_rpm <= 0:
        raise ValueError("explicit positive full-scale wheel RPM is required")
    gain = (60/(2*pi))*(1000/full_scale_rpm)
    return tuple(round(max(-1000,min(1000,v*gain))) for v in (cmd.left,cmd.right))
