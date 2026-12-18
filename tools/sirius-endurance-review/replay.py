"""True RViz replay of one endurance archive, with its own recorded Gazebo RGB frames."""
import argparse
import array
import bisect
import csv
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TransformStamped
from rclpy.node import Node
from rosgraph_msgs.msg import Clock
from sensor_msgs.msg import Image
from tf2_ros import TransformBroadcaster
from visualization_msgs.msg import Marker, MarkerArray

sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"sirius-live-review"))
from live_rviz import Viewer
from sirius_gazebo_experiment.logic import relative_to_start


def read(p):
    with p.open(newline="",encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def pos(row):
    return tuple(float(row[k]) for k in ("x_m","y_m","z_m"))


def yaw(row):
    x,y,z,w=(float(row["q"+k]) for k in "xyzw")
    return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))


def rosstamp(ns):
    sec,nano=divmod(int(ns),10**9)
    return Time(sec=sec,nanosec=nano)


def stadium():
    r,l=2.5,12.
    out=[(0.,0.,.03),(l,0.,.03)]
    out += [(l+r*math.cos(a),r+r*math.sin(a),.03) for a in [math.pi*(i/50-.5) for i in range(1,51)]]
    out += [(0.,2*r,.03)]
    out += [(r*math.cos(a),r+r*math.sin(a),.03) for a in [math.pi*(i/50+.5) for i in range(1,51)]]
    return out


class Replay(Node):
    marker=staticmethod(Viewer.marker)
    trail=Viewer.trail
    robot=Viewer.robot
    text=Viewer.text
    yaw=staticmethod(Viewer.yaw)

    def __init__(self,args):
        super().__init__("endurance_replay_no_control")
        self.clock=self.create_publisher(Clock,"/clock",10)
        self.tf=TransformBroadcaster(self)
        self.rgb=self.create_publisher(Image,"/sirius_endurance_replay/rgb",10)
        self.shapes=self.create_publisher(MarkerArray,"/sirius_endurance_replay/model",10)
        self.wheels={}  # archive contains chassis poses, not per-wheel joint angles
        plan_csv=args.archive/"corridor_plan.csv"
        self.plan=[(float(r["x_m"]),float(r["y_m"]),.03) for r in read(plan_csv)] if plan_csv.exists() else stadium()
        map_json=args.archive/"corridor_map.json"
        self.walls=json.loads(map_json.read_text())["wall_rectangles"] if map_json.is_file() else []
        self.previous_view_ids=set()
        self.want=args.result
        self.follow=None
        a,b=[read(args.archive/n) for n in ("SQRTVINS_pose.csv","Gazebo_ground_truth.csv")]
        if not a or not b: raise RuntimeError("Original poses missing; cannot draw a substitute.")
        self.at=[int(row["stamp_ns"]) for row in a]; self.bt=[int(row["stamp_ns"]) for row in b]
        if any(u>=v for timestamps in (self.at,self.bt) for u,v in zip(timestamps,timestamps[1:])):
            raise RuntimeError("Pose stream timestamps must strictly increase; no sorting hides resets.")
        j=min(range(len(b)),key=lambda k:abs(self.bt[k]-self.at[0]))
        self.a=[relative_to_start(pos(r),yaw(r),pos(a[0]),yaw(a[0])) for r in a]
        self.b=[relative_to_start(pos(r),yaw(r),pos(b[j]),yaw(b[j])) for r in b]
        self.cum=[0.]
        for u,v in zip(self.b,self.b[1:]):
            self.cum.append(self.cum[-1]+math.dist(u[:2],v[:2]))

    def draw(self,stamp,raw,width,height):
        ros=rosstamp(stamp)
        self.clock.publish(Clock(clock=ros))
        im=Image()
        im.header.stamp,im.header.frame_id=ros,"rgb_replay"
        im.width,im.height,im.encoding,im.step=width,height,"rgb8",3*width
        im.data=array.array("B",raw)
        self.rgb.publish(im)
        i=max(0,bisect.bisect_right(self.at,stamp)-1)
        j=max(0,bisect.bisect_right(self.bt,stamp)-1)
        x,y,_,angle=self.a[i]
        # One coherent RViz MarkerArray in a body-centred view. Relative pose,
        # traces and wall locations use the exact same recorded origin per frame.
        # This is a moving camera coordinate change, not inferred motion.
        def tf_pose():
            m=TransformStamped()
            m.header.frame_id,m.header.stamp,m.child_frame_id="route",ros,"rover_vio_live"
            m.transform.translation.z=.08
            m.transform.rotation=Viewer.yaw(angle)
            return m
        self.tf.sendTransform(tf_pose())
        vp=[(a-x,b-y,.10) for a,b,_,_ in self.a[max(0,i-290):i+1:3]]+[(0.,0.,.10)]
        gp=[(a-x,b-y,.07) for a,b,_,_ in self.b[max(0,j-290):j+1:3]]
        ms=[self.trail(2,gp,ros,(.97,.66,.27,1.),.04),self.trail(3,vp,ros,(.33,.91,.76,1.),.04)]
        cuts=[]
        run=[]
        for a,b,c in self.plan:
            if max(abs(a-x),abs(b-y))<=19:
                run.append((a-x,b-y,c))
            elif run:
                if len(run)>=2:cuts.append(run)
                run=[]
        if len(run)>=2:cuts.append(run)
        if len(cuts)>=2 and (self.plan[0][:2]==self.plan[-1][:2]) and cuts[-1][-1]==cuts[0][0]:
            cuts=[cuts[-1]+cuts[0][1:]]+cuts[1:-1]
        moving_ids=set()
        for k,points in enumerate(cuts):
            key=1200+k
            moving_ids.add(key)
            ms.append(self.trail(key,points,ros,(.43,.64,.99,1.),.045))
        for k,(a,b,c,d) in enumerate(self.walls):
            if a-x>16 or x-c>16 or b-y>16 or y-d>16:continue
            key=900+k
            moving_ids.add(key)
            ms.append(self.marker(key,Marker.CUBE,ros,(.30,.44,.52,.38),(c-a,d-b,1.82),((a+c)*.5-x,(b+d)*.5-y,.91)))
        for key in self.previous_view_ids-moving_ids:
            old=Marker()
            old.header.frame_id,old.header.stamp="route",ros
            old.ns,old.id,old.action="sirius_live",key,Marker.DELETE
            ms.append(old)
        self.previous_view_ids=moving_ids
        ms+=self.robot(0.,0.,angle,ros)
        ms.append(self.text(5,f"REPLAY/LOGS/{self.want}",ros,(0.,0.,1.05),.12,(.90,.96,1.,1.)))
        ms.append(self.text(6,f"~{self.cum[j]:.0f}m/{stamp/1e9:.1f}s",ros,(0.,0.,.84),.105,(.79,.93,.85,1.)))
        self.shapes.publish(MarkerArray(markers=ms))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path)
    p.add_argument("--result",choices=["PASS","PARTIAL"],required=True)
    p.add_argument("--fps",type=float,default=25.)
    args=p.parse_args()
    if (args.archive/"pose_source.txt").read_text().strip()!="sqrtvins":
        raise SystemExit("Source is not continuous stereo/IMU-based Gazebo VIO")
    timestamps=read(args.archive/"RGBVideo_timestamps.csv")
    fn=args.archive/"RGBVideo_log.mp4"
    v=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
         "stream=width,height,nb_frames","-of","json",str(fn)],text=True))["streams"][0]
    w,h=v["width"],v["height"]
    if not timestamps or int(v["nb_frames"])!=len(timestamps):
        raise ValueError("Source RGB frame/timestamp count mismatch")
    clock_ns=[int(row["ros_stamp_ns"]) for row in timestamps]
    if any(u>=v for u,v in zip(clock_ns,clock_ns[1:])):
        raise ValueError("RGB evidence timestamps must strictly increase")
    if [int(row["frame_index"]) for row in timestamps]!=list(range(len(timestamps))):
        raise ValueError("RGB evidence frame indices must be contiguous")
    rclpy.init()
    n=Replay(args)
    start=time.monotonic()
    while (not n.shapes.get_subscription_count() or not n.rgb.get_subscription_count()) and time.monotonic()-start<12:
        rclpy.spin_once(n,timeout_sec=.12)
    if not n.shapes.get_subscription_count() or not n.rgb.get_subscription_count():raise RuntimeError("RViz view not connected to both displays")
    command=["ffmpeg","-nostdin","-v","error","-i",str(fn),"-f","rawvideo","-pix_fmt","rgb24","-"]
    before=time.monotonic()
    with subprocess.Popen(command,stdout=subprocess.PIPE) as decode:
        for k,stamp in enumerate(clock_ns):
            data=decode.stdout.read(w*h*3)
            if len(data)!=w*h*3:raise RuntimeError(f"Truncated recorded camera frame {k}")
            n.draw(stamp,data,w,h)
            time.sleep(max(.004,before+(k+1)/args.fps-time.monotonic()))
        if decode.wait():raise RuntimeError("FFmpeg RGB decode failed")
    for _ in range(20):
        n.draw(stamp,data,w,h)
        time.sleep(.06)
    print(f"REPLAY {args.result} from {len(timestamps)} actual Gazebo RGB frames; no controller is running",flush=True)
    n.destroy_node()
    if rclpy.ok(): rclpy.shutdown()


if __name__=="__main__":main()
