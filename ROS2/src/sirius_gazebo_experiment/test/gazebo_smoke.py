"""Check actual ROS messages and physics; run beside the specified launch."""
import argparse
from collections import defaultdict
import json
import math
import time
import rclpy
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PoseWithCovarianceStamped, Vector3Stamped, Twist
from nav_msgs.msg import Odometry
from sensor_msgs.msg import CompressedImage, Imu, Image, JointState
from std_msgs.msg import String
from rosgraph_msgs.msg import Clock
from sirius_gazebo_experiment.logic import stereo_pair_metrics

EXPECTED={s+"_"+p for s in ("left","right") for p in ("front","middle","rear")}


def ns(t):
    return t.sec*1000000000+t.nanosec


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--source",choices=["sqrtvins","truth_smoke"],required=True)
    ap.add_argument("--timeout",type=float,default=210.)
    ap.add_argument("--profile",choices=["short","long"],default="short")
    a=ap.parse_args()
    rclpy.init()
    n=rclpy.create_node("gazebo_acceptance")
    stamps=defaultdict(list)
    last={}
    gt=[]
    joints={}
    turned=set()
    statuses=set()
    movement=set()
    observed_clock=0
    first_clock=last_clock_wall=first_clock_wall=None
    stop_clock=None
    wheel_journal=[]
    marker=0.
    pre="/sirius_gz/"
    def observe(key,m):
        stamps[key].append(ns(m.header.stamp))
        last[key]=m
        if isinstance(m,(JointState,Vector3Stamped)) and key!="joints":
            if key!="slip":
                assert list(m.name)==["left","right"] and all(abs(v)<=12.000001 for v in m.velocity)
                if any(abs(v)>1e-5 for v in m.velocity): movement.add(key)
                if key=="control": wheel_journal.append((stamps[key][-1]/1e9,*m.velocity))
            else:
                assert (m.vector.x,m.vector.y,m.vector.z)==(0.,0.,0.)
                assert m.header.frame_id=="zero_stub"
        if key=="ground":
            p=m.pose.pose.position
            gt.append((p.x,p.y,p.z))
        if key=="joints":
            for k,v in zip(m.name,m.position):
                k=k.rsplit("::",1)[-1]
                if k in EXPECTED:
                    if abs(v-joints.setdefault(k,v))>.2: turned.add(k)
    def status(m):
        statuses.add(m.data)
    def clock(m): 
        nonlocal observed_clock, first_clock, last_clock_wall, first_clock_wall
        tick=ns(m.clock)
        if tick<=observed_clock: return
        observed_clock=tick
        last_clock_wall=time.monotonic()
        if first_clock is None: first_clock,first_clock_wall=tick,last_clock_wall
    subs=[n.create_subscription(Clock,"/clock",clock,qos_profile_sensor_data),
          n.create_subscription(String,pre+"control/status",status,10)]
    for key,cls,topic in (
        ("imu",Imu,pre+"sensors/imu"),("filtered",Imu,pre+"nav/imu_filtered"),
        ("left",Image,pre+"sensors/nav_left/image"),("right",Image,pre+"sensors/nav_right/image"),
        ("rgb",Image,pre+"sensors/rgb/image"),("ground",Odometry,pre+"diagnostic/ground_truth"),
        ("joints",JointState,pre+"diagnostic/joints"),("slip",Vector3Stamped,pre+"control/slip_stub"),
        *([("trackhist",CompressedImage,"/ov_srvins/trackhist/compressed")] if a.profile=="long" else []),
        ("control",JointState,pre+"control/wheels"),
        *[(f"uart{uart}",JointState,pre+f"motors/controller_{i}/uart{uart}_preview")
          for i,uart in enumerate((0,2,3),start=1)],
        *([("vio_pose",PoseWithCovarianceStamped,"/ov_srvins/poseimu"),
           ("vio_odom",Odometry,"/ov_srvins/odomimu")] if a.source=="sqrtvins" else [])):
        subs.append(n.create_subscription(cls,topic,lambda m,k=key:observe(k,m),qos_profile_sensor_data))
    def rate(k):
        t=stamps[k]
        return (len(t)-1)*1e9/(t[-1]-t[0]) if len(t)>1 and t[-1]>t[0] else 0
    start=time.monotonic()
    u={"control","uart0","uart2","uart3"}
    good=False
    try:
        while time.monotonic()-start<a.timeout:
            rclpy.spin_once(n,timeout_sec=.05)
            marker=gt[-1][0]-gt[0][0] if len(gt)>1 else 0.
            if "goal" in statuses:
                if stop_clock is None: stop_clock=observed_clock
                if observed_clock-stop_clock>1000000000:
                    good=True
                    break
        rates={k:round(rate(k),2) for k in stamps}
        stereo=stereo_pair_metrics(stamps["left"],stamps["right"])
        wall_span=last_clock_wall-first_clock_wall if first_clock_wall is not None else 0.
        sim_span=(observed_clock-first_clock)/1e9 if first_clock is not None else 0.
        goal=(9.,.08) if a.profile=="long" else (3.,0.)
        err=math.dist(gt[-1][:2],goal) if gt else None
        moving=[.04*(l+r) for _,l,r in wheel_journal if abs(l)+abs(r)>1e-8]
        derivatives=[(b[i]-a[i])/(b[0]-a[0]) for a,b in zip(wheel_journal,wheel_journal[1:])
            for i in (1,2) if b[0]>a[0] and abs(a[1])+abs(a[2])>1e-8 and abs(b[1])+abs(b[2])>1e-8]
        result={"source":a.source,"profile":a.profile,"clock_s":observed_clock/1e9,"displacement_m":marker,
                "world_goal_error_m":err, "moving_command_min_max_m_s":[min(moving),max(moving)] if moving else None,
                "wheel_slew_rms_rad_s2":math.sqrt(sum(d*d for d in derivatives)/len(derivatives)) if derivatives else None,
                "wheel_slew_peak_rad_s2":max(map(abs,derivatives),default=0.),
                "rtf_sim_s_per_wall_s":round(sim_span/wall_span,4) if wall_span>0 else None,
                "stereo_input_pairing":stereo,
                "vio_visual_corrections":len(stamps["vio_pose"]),
                "vio_imu_propagation":len(stamps["vio_odom"]),
                "first_world_xyz":gt[0] if gt else None,"last_world_xyz":gt[-1] if gt else None,
                "per_topic_rate_hz":rates,"motors_moved":sorted(turned),"statuses":sorted(statuses)}
        print(json.dumps(result),flush=True)
        assert good,"did not reach goal and settle for 1 s in Gazebo /clock"
        assert observed_clock>0 and gt and marker>2.5
        if a.profile=="long":
            assert a.source=="sqrtvins"
            assert marker>8.7 and err<.30 and gt[-1][2]>.05
            assert max(y for _,y,_ in gt)>.55 and min(y for _,y,_ in gt)<-.48
            assert len(stamps["trackhist"])>150 and rates["trackhist"]>=20.
            assert len(derivatives)>300 and max(map(abs,derivatives))<25.
            assert .36<max(moving)<.62 and min(moving)>-.02
        else:
            assert abs(gt[-1][0]-3.)<.18 and abs(gt[-1][1])<.3
        settled=[p for p in gt[-15:]]
        assert len(settled)==15 and max(math.dist(settled[0],p) for p in settled)<.04
        assert turned==EXPECTED,turned
        assert movement==u,movement
        assert all(tuple(last[k].velocity)==(0,0) for k in u)
        for k,lo,hi in [("imu",160,210),("filtered",155,210),("left",23,32),("right",23,32),
                        ("rgb",23,32),("slip",150,210),("control",45,51)]:
            assert lo<=rates.get(k,0)<=hi,(k,rates)
        assert stereo["pair_fraction"]>=.90 and 23<=stereo["pair_hz"]<=32,stereo
        if a.source=="sqrtvins":
            assert len(stamps["vio_pose"])>60 and len(stamps["vio_odom"])>180
            assert 15<=rates["vio_pose"]<=32 and 100<=rates["vio_odom"]<=210,rates
            assert last["vio_odom"].header.frame_id=="global"
        return 0
    finally:
        n.destroy_node()
        if rclpy.ok(): rclpy.shutdown()


if __name__=="__main__":
    raise SystemExit(main())
