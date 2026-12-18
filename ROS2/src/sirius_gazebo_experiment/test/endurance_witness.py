"""A read-only witness for cumulative physical Gazebo distance; never drives hardware or ROS."""
import argparse
import dataclasses
import json
import math
import struct
from pathlib import Path
import time

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data as qos
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Imu, Image, JointState, CompressedImage
from std_msgs.msg import String
from sirius_control_experiment.model import Params
from sirius_gazebo_experiment.logic import relative_to_start
from sirius_gazebo_experiment.loop_route import LoopRoute, wrap


def ns(m):
    return m.sec*1000000000+m.nanosec


def unpack(p):
    xyz=(p.position.x,p.position.y,p.position.z)
    q=p.orientation
    h=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
    return xyz,h


@dataclasses.dataclass
class Rate:
    first: float=0.
    last: float=0.
    count: int=0

    def seen(self,t):
        if self.count==0: self.first=t
        self.last=t
        self.count+=1

    def hz(self):
        return (self.count-1)/(self.last-self.first) if self.last>self.first else 0.


class Witness:
    def __init__(self,node):
        self.n=node
        self.route=LoopRoute(Params())
        self.wrap=0
        self.last=None
        self.last_from_start=None
        self.latest_truth=None
        self.truth0=None
        self.vio0=None
        self.progress=0.
        self.distance=0.
        self.reverse_distance=0.
        self.cross_track=0.
        self.max_wheel=0.
        self.max_actual=0.
        self.max_cmd_linear=0.
        self.wb=[]
        self.rates={}
        self.ate_n=0
        self.ate_sum2=0.
        self.ate_max=0.
        self.visual_error=None
        self.status="waiting"
        self.stop_status=None
        self.clock=0.
        self.first_clock=None
        self.first_wall=None
        self.last_wall=None
        self.movement_start=None
        self.laps=[]
        pre="/sirius_gz/"
        topics=[
            (Clock,"/clock",self.clock_cb),
            (Odometry,pre+"diagnostic/ground_truth",self.ground),
            (Odometry,"/ov_srvins/odomimu",lambda m:self.seen("vio_prediction",m)),
            (PoseWithCovarianceStamped,"/ov_srvins/poseimu",self.vio),
            (Imu,pre+"sensors/imu",lambda m:self.seen("imu",m)),
            (Imu,pre+"nav/imu_filtered",lambda m:self.seen("imu_filter",m)),
            (JointState,pre+"control/wheels",self.wheels),
            (String,pre+"control/status",self.status_cb),
        ]
        self.subs=[self.n.create_subscription(cls,t,cb,qos) for cls,t,cb in topics]
        # These standard ROS image messages begin with Header in CDR. Only
        # inspect the stamp; do not deserialize sensor/track frame payload twice.
        for key,topic,cls in (("nav_left",pre+"sensors/nav_left/image",Image),
                  ("nav_right",pre+"sensors/nav_right/image",Image),
                  ("rgb",pre+"sensors/rgb/image",Image),
                  ("native_tracks","/ov_srvins/trackhist/compressed",CompressedImage)):
            self.subs.append(self.n.create_subscription(cls,topic,
                lambda data,k=key:self.seen_image(k,data),qos,raw=True))

    def seen_image(self,key,data):
        if len(data)<12 or data[0]!=0 or data[1] not in (0,1):
            return
        sec,nanosec=struct.unpack_from("<iI" if data[1] else ">iI",data,4)
        if sec>=0 and 0<=nanosec<10**9:
            self.rates.setdefault(key,Rate()).seen(sec+nanosec*1e-9)

    def seen(self,key,m):
        self.rates.setdefault(key,Rate()).seen(ns(m.header.stamp)*1e-9)

    def clock_cb(self,m):
        t=ns(m.clock)*1e-9
        if t<=self.clock:return
        self.clock=t
        self.last_wall=time.monotonic()
        if self.first_clock is None:
            self.first_clock=t
            self.first_wall=self.last_wall

    def wheels(self,m):
        self.seen("control",m)
        if len(m.velocity)==2:
            self.max_wheel=max(self.max_wheel,*map(abs,m.velocity))
            self.max_cmd_linear=max(self.max_cmd_linear,.04*sum(m.velocity))

    def status_cb(self,m):
        self.status=m.data
        if m.data=="estimate_outside_route_envelope": self.stop_status=m.data

    def ground(self,m):
        self.seen("truth",m)
        xyz,h=unpack(m.pose.pose)
        t=ns(m.header.stamp)*1e-9
        if self.truth0 is None:
            self.truth0=(xyz,h)
        x,y,_,yaw=relative_to_start(xyz,h,*self.truth0)
        s,_,_,cross,_=self.route.nearest(x,y)
        self.cross_track=max(self.cross_track,cross)
        if self.last is not None:
            t0,a,b,ya=self.last
            dx,dy=x-a,y-b
            ds=math.hypot(dx,dy)
            p=(s-self.last_from_start+self.route.perimeter/2)%self.route.perimeter-self.route.perimeter/2
            heading=ya+.5*wrap(yaw-ya)
            signed=dx*math.cos(heading)+dy*math.sin(heading)
            if t>t0 and ds<1.:
                if ds>5e-5 and self.movement_start is None: self.movement_start=t0
                self.distance+=ds
                self.progress+=p
                if signed<-.0001:self.reverse_distance+=-signed
                if self.progress>=(self.wrap+1)*self.route.perimeter:
                    self.wrap+=1
                    self.laps.append(dict(index=self.wrap,stamp=t,actual_distance_m=self.distance,
                                          cross_track_m=cross,visual_error_m=self.visual_error))
            elif ds>=1.:
                self.stop_status="non-continuous_ground_truth_pose"
        self.last=(t,x,y,yaw)
        self.last_from_start=s
        self.latest_truth=(t,x,y,yaw)
        self.wb.append((t,x,y))
        while self.wb and self.wb[0][0]<t-.22:self.wb.pop(0)
        if self.wb and t-self.wb[0][0]>=.16:
            a=self.wb[0]
            self.max_actual=max(self.max_actual,math.hypot(x-a[1],y-a[2])/(t-a[0]))

    def vio(self,m):
        self.seen("vio_visual",m)
        xyz,h=unpack(m.pose.pose)
        if self.vio0 is None:self.vio0=(xyz,h)
        if self.latest_truth is None:return
        t=ns(m.header.stamp)*1e-9
        tr=self.latest_truth
        if abs(t-tr[0])>.04:return
        x,y,_,_=relative_to_start(xyz,h,*self.vio0)
        err=math.hypot(x-tr[1],y-tr[2])
        self.ate_n+=1
        self.ate_sum2+=err**2
        self.ate_max=max(self.ate_max,err)
        self.visual_error=err

    def summary(self,args,passed=False):
        duration=self.clock-self.first_clock if self.first_clock is not None else 0.
        wall=self.last_wall-self.first_wall if self.first_wall is not None else 0.
        rtf=duration/wall if wall>0 and duration>0 else 0.
        moving=max(0.,self.clock-self.movement_start) if self.movement_start is not None else 0.
        pace=self.distance/moving if moving>0 else 0.
        estimate_h=7000/(rtf*pace*3600) if pace*rtf>0 else None
        return dict(target_m=args.distance_m, cumulative_ground_truth_m=self.distance, laps=self.wrap,
          simulated_time_s=self.clock,moving_time_s=moving,wall_s=wall,rtf=rtf,average_moving_m_s=pace,
          observed_peak_physical_m_s=self.max_actual,peak_command_linear_m_s=self.max_cmd_linear,
          peak_command_wheel_rad_s=self.max_wheel,reverse_distance_m=self.reverse_distance,
          max_true_cross_track_m=self.cross_track,visual_aligned_xy_samples=self.ate_n,
          visual_aligned_xy_rmse_m=math.sqrt(self.ate_sum2/self.ate_n) if self.ate_n else None,
          visual_aligned_xy_max_m=self.ate_max,estimated_7km_wall_h=estimate_h,status=self.status,
          abort_condition=self.stop_status,rates_hz={k:v.hz() for k,v in self.rates.items()},lap_log=self.laps,
          medium_acceptance_or_7km_passed=passed, resource_eligible=bool(passed and estimate_h and estimate_h<5.37))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--distance-m",type=float,required=True)
    p.add_argument("--timeout",type=float,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    rclpy.init()
    n=rclpy.create_node("sirius_read_only_endurance_witness")
    w=Witness(n)
    start=time.monotonic()
    next_log=start
    reasons=[]
    try:
        while time.monotonic()-start<args.timeout and w.distance<args.distance_m and w.stop_status is None:
            rclpy.spin_once(n,timeout_sec=.03)
            if time.monotonic()>=next_log:
                q=w.summary(args)
                args.out.write_text(json.dumps(q,indent=2)+"\n")
                print(f"stamina status: {w.distance:.3f} m, {w.wrap} laps, sim {w.clock:.3f}s, RTF {q['rtf']:.3f}, {w.status}",flush=True)
                next_log=time.monotonic()+15
            if w.clock>18 and w.movement_start is None:
                w.stop_status="no_motion_after_warmup"
            node_clock_warm=w.clock>18 and w.rates.get("vio_visual",Rate()).count>30
            if node_clock_warm and w.clock-w.rates["vio_visual"].last>2:
                w.stop_status="visual_updates_absent_for_2_sim_seconds"
        q=w.summary(args)
        if w.distance<args.distance_m:reasons.append("distance")
        if w.stop_status:reasons.append(w.stop_status)
        if w.wrap<math.floor(args.distance_m/w.route.perimeter)-1:reasons.append("not enough forward loops")
        if w.max_wheel>12.000001 or w.max_actual<.69 or w.reverse_distance>.10:reasons.append("wheel/speed/sign")
        if w.cross_track>.60:reasons.append("left the intended physical corridor")
        for k,low,high in [("vio_visual",18,32),("vio_prediction",100,210),("imu",155,210),
                           ("nav_left",22,32),("nav_right",22,32),("native_tracks",4.1,6.5),("control",46,51)]:
            if not low<=q["rates_hz"].get(k,0.)<=high:reasons.append("rate:"+k)
        final=w.summary(args,not reasons)
        final["failures"]=reasons
        args.out.write_text(json.dumps(final,indent=2)+"\n")
        print(json.dumps(final),flush=True)
        return bool(reasons)
    finally:
        n.destroy_node()
        if rclpy.ok(): rclpy.shutdown()


if __name__=="__main__":raise SystemExit(main())
