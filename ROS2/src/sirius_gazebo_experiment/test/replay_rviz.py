"""Republish the actual Gazebo/√VINS log in RViz's route frame. Sends no motion."""
import argparse
import bisect
import csv
import math
from pathlib import Path
import time

import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import Point, TransformStamped
from rosgraph_msgs.msg import Clock
from std_msgs.msg import ColorRGBA
from tf2_ros import TransformBroadcaster
from visualization_msgs.msg import Marker, MarkerArray
from sirius_gazebo_experiment.logic import relative_to_start


def load_csv(p):
    with p.open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def stamp_ns(r):
    return int(r["stamp_ns"])


def time_msg(ns):
    s,n=divmod(int(ns),10**9)
    return Time(sec=s,nanosec=n)


def xyz(r):
    return tuple(float(r[k]) for k in ("x_m","y_m","z_m"))


def yaw(r):
    x,y,z,w=(float(r["q"+k]) for k in "xyzw")
    return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))


def marker(i,kind,t,color=(1.,1.,1.),alpha=1.,scale=(.04,.04,.04)):
    m=Marker()
    m.header.frame_id="route"
    m.header.stamp=t
    m.ns="sirius"
    m.id=i
    m.type=kind
    m.pose.orientation.w=1.
    m.action=Marker.ADD
    m.color=ColorRGBA(r=color[0],g=color[1],b=color[2],a=alpha)
    m.scale.x,m.scale.y,m.scale.z=scale
    return m


def line(i,pts,t,color,width):
    m=marker(i,Marker.LINE_STRIP,t,color,1.,(width,0.,0.))
    m.points=[Point(x=float(x),y=float(y),z=float(z)) for x,y,z in pts]
    return m


def label(i,text,x,y,t,color,sz):
    m=marker(i,Marker.TEXT_VIEW_FACING,t,color,1.,(0.,0.,sz))
    m.text=text
    m.pose.position=Point(x=x,y=y,z=.18)
    return m


def path_marks(rows,t):
    xy=[(float(r["x_m"]),float(r["y_m"]),.04) for r in rows]
    p=line(1,xy,t,(.38,.61,.98),.048)
    pts=marker(2,Marker.SPHERE_LIST,t,(.51,.71,1.),1.,(.065,.065,.065))
    pts.points=[Point(x=x,y=y,z=z) for x,y,z in xy]
    goal=marker(3,Marker.SPHERE,t,(.99,.77,.25),1.,(.19,.19,.19))
    goal.pose.position=Point(x=xy[-1][0],y=xy[-1][1],z=.13)
    return [p,pts,goal]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run",type=Path)
    ap.add_argument("--rate",type=float,default=1.15)
    ap.add_argument("--status",choices=("PASS","PARTIAL"),required=True)
    args=ap.parse_args()
    if (args.run/"pose_source.txt").read_text().strip()!="sqrtvins":
        raise SystemExit("RViz review expects sensor-driven VIO footage, not truth source")
    vio=load_csv(args.run/"SQRTVINS_pose.csv")
    truth=load_csv(args.run/"Gazebo_ground_truth.csv")
    route=load_csv(args.run/"path.csv")
    if not vio or not truth: raise SystemExit("no VIO and GT poses to replay")
    vt=[stamp_ns(r) for r in vio]
    gt=[stamp_ns(r) for r in truth]
    first,last=vt[0],min(vt[-1],gt[-1])
    j=min(range(len(gt)),key=lambda i:abs(gt[i]-first))
    tv=truth[j]
    # Same one-time alignment per stream; diagnostic GT never enters /control.
    v=[relative_to_start(xyz(r),yaw(r),xyz(vio[0]),yaw(vio[0])) for r in vio]
    g=[relative_to_start(xyz(r),yaw(r),xyz(tv),yaw(tv)) for r in truth[j:]]
    gt=gt[j:]
    n=rclpy.create_node("sirius_rviz_replay")
    pub=n.create_publisher(MarkerArray,"/sirius_review/markers",10)
    clock=n.create_publisher(Clock,"/clock",10)
    tf=TransformBroadcaster(n)
    def tick(ns):
        t=time_msg(ns)
        clock.publish(Clock(clock=t))
        a=max(0,bisect.bisect_right(vt,ns)-1)
        b=max(0,bisect.bisect_right(gt,ns)-1)
        x,y,_,h=v[a]
        m=marker(8,Marker.ARROW,t,(.36,.95,.82),1.,(.44,.12,.13))
        m.pose.position=Point(x=x,y=y,z=.14)
        m.pose.orientation.z,m.pose.orientation.w=math.sin(h/2),math.cos(h/2)
        xform=TransformStamped()
        xform.header.frame_id,xform.header.stamp,xform.child_frame_id="route",t,"rover_vio"
        xform.transform.translation.x,xform.transform.translation.y=x,y
        xform.transform.translation.z=.1
        xform.transform.rotation=m.pose.orientation
        tf.sendTransform(xform)
        trail=lambda seq,k,z:[(x0,y0,z) for x0,y0,_,_ in seq[:k+1:3]]+[(seq[k][0],seq[k][1],z)]
        ms=path_marks(route,t)
        ms += [line(5,trail(g,b,.077),t,(.98,.67,.32),.047),line(6,trail(v,a,.11),t,(.34,.89,.71),.036),m,
               label(10,"SIRIUS / GAZEBO + sqrtVINS",4.5,2.30,t,(.93,.97,1.),.26),
               label(11,"PLAN",1.5,1.67,t,(.48,.69,1.),.20),
               label(12,"VIO + TF",4.5,1.67,t,(.34,.89,.71),.20),
               label(13,"TRUTH (DIAGNOSTIC)",7.8,1.67,t,(.98,.67,.32),.20),
               label(14,f"ROS clock {ns/1e9:05.2f} s   |   verified run: {args.status}",4.5,-2.05,t,(.77,.84,.91),.20)]
        pub.publish(MarkerArray(markers=ms))
    start=time.monotonic()
    while pub.get_subscription_count()==0 and time.monotonic()-start<12:
        rclpy.spin_once(n,timeout_sec=.15)
    if pub.get_subscription_count()==0: raise RuntimeError("RViz did not subscribe")
    try:
        for _ in range(16):
            tick(first)
            time.sleep(.06)
        begin=time.monotonic()
        while (ns:=round(first+(time.monotonic()-begin)*1e9*args.rate))<last:
            tick(ns)
            time.sleep(.05)
        for _ in range(55):
            tick(last)
            time.sleep(.05)
        print("RViz markers replayed from original measurement time",first,last,flush=True)
    finally:
        n.destroy_node()
        rclpy.shutdown()


if __name__=="__main__":
    rclpy.init()
    main()
