"""Simulation-only driver, NAV preprocessing, control nodes and distinct logs."""
import collections
import csv
import json
import math
import os
from pathlib import Path
import queue
import subprocess
import threading
import time

import rclpy
from rclpy.node import Node
from rclpy.executors import ExternalShutdownException
from rclpy.qos import qos_profile_sensor_data as SENSOR_QOS
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist, Vector3Stamped
from nav_msgs.msg import Odometry
from sensor_msgs.msg import CompressedImage, Image, Imu, JointState
from std_msgs.msg import String

from sirius_control_experiment.model import Command, Route, normalized
from .loop_route import LoopRoute
from .logic import (bridge_twist, control_settings, image_rgb_rows, observer_settings,
                    limit_wheel_slew, relative_to_start, route_distance, sample_dt)


def stamp(h):
    return h.stamp.sec * 1000000000 + h.stamp.nanosec


def vec(v):
    return (v.x,v.y,v.z)


def wheel(msg, limit):
    if list(msg.name)==["left","right"] and len(msg.velocity)==2 and all(
            math.isfinite(v) and abs(v)<=limit+1e-6 for v in msg.velocity):
        return tuple(msg.velocity)
    return None


class ExpNode(Node):
    def p(self,name,default):
        return self.declare_parameter(name,default).value

    def listen(self,cls,topic,cb,qos=10):
        return self.create_subscription(cls,topic,cb,qos)

    def now(self):
        return self.get_clock().now().nanoseconds

    def cache(self,msg,value):
        return stamp(msg.header),time.monotonic(),value

    def fresh(self,cached,age):
        return cached is not None and sample_dt(self.now(),cached[0],age) and time.monotonic()-cached[1] <= age

    def wheel_state(self,lr):
        m=JointState()
        m.header.stamp=self.get_clock().now().to_msg()
        m.name=["left","right"]
        m.velocity=list(lr)
        return m


class FilterIMU(ExpNode):
    def __init__(self):
        super().__init__("Filter")
        _,_,self.alpha=observer_settings(self.p("observer_csv",""))
        self.out=self.create_publisher(Imu,"nav/imu_filtered",SENSOR_QOS)
        self.listen(Imu,"sensors/imu",self.recv,SENSOR_QOS)
        self.last=0
        self.f=None

    def recv(self,msg):
        t=stamp(msg.header)
        item=(*vec(msg.angular_velocity),*vec(msg.linear_acceleration))
        if not t or not all(map(math.isfinite,item)):
            return
        if t<=self.last:
            # Ignore reordered frames; reset filter after a large clock jump.
            if self.last-t < 1000000000:
                return
            self.f=None
        if t-self.last > 100000000:
            self.f=None
        self.last=t
        self.f=item if self.f is None else tuple(a+self.alpha*(b-a) for a,b in zip(self.f,item))
        a,g=msg.angular_velocity,msg.linear_acceleration
        a.x,a.y,a.z,g.x,g.y,g.z=self.f
        self.out.publish(msg)


class Observer(ExpNode):
    def __init__(self):
        super().__init__("Observer_calc")
        rate,self.age,_=observer_settings(self.p("observer_csv",""))
        self.limit=control_settings(self.p("control_csv","")).wheel_limit
        self.out=self.create_publisher(Vector3Stamped,"control/slip_stub",10)
        self.pose=self.cmd=None
        self.listen(Odometry,"nav/selected",lambda m:setattr(self,"pose",self.cache(m,m.pose.pose)),SENSOR_QOS)
        self.listen(JointState,"control/wheels",self.read_command)
        self.timer=self.create_timer(1/rate,self.tick)

    def read_command(self,m):
        val=wheel(m,self.limit)
        self.cmd=self.cache(m,val) if val is not None else None

    def tick(self):
        if self.fresh(self.pose,self.age) and self.fresh(self.cmd,self.age):
            m=Vector3Stamped()
            m.header.stamp=self.get_clock().now().to_msg()
            m.header.frame_id="zero_stub"
            self.out.publish(m)


class Controller(ExpNode):
    def __init__(self):
        super().__init__("Control_calc_and_send")
        self.stadium=self.p("stadium",False)
        self.corridor=self.p("corridor_network",False)
        self.contact_stop_only=self.p("contact_stop_only",False)
        self.last_env_log_ns=0
        self.floor_seen=0
        if self.contact_stop_only:
            from ros_gz_interfaces.msg import Contacts
            from .contact_profile import collision_pair
            self.pair_kind=collision_pair
            self.contact_event=self.create_publisher(String,"diagnostic/sim_contact",10)
            self.listen(Contacts,"diagnostic/wall_contacts",self.read_contact,10)
            if self.p("contact_floor_fixture",False):
                self.listen(Contacts,"diagnostic/floor_contacts_probe",self.read_contact,SENSOR_QOS)
        self.envelope_history=collections.deque(maxlen=10)
        route_file=self.p("path_csv","")
        ctl=control_settings(self.p("control_csv",""))
        if self.corridor:
            from .corridor_network import CorridorRoute
            self.route=CorridorRoute(ctl)
        elif self.stadium:
            self.route=LoopRoute(ctl)
        else:
            self.route=Route.from_csv(route_file)
            self.route.p=ctl
        _,self.age,_=observer_settings(self.p("observer_csv",""))
        self.vio=self.p("vio",True)
        self.arm_after=self.p("arm_after_sim_s",5.)
        self.slew=self.p("wheel_slew_rad_s2",0.)
        self.last_pair=(0.,0.)
        self.last_tick=self.now()
        self.pose=self.slip=self.correction=self.anchor=None
        self.latched=None
        self.frame,self.child=("global","imu") if self.vio else ("world","base_link")
        self.listen(Odometry,"nav/selected",self.read_pose,SENSOR_QOS)
        self.listen(Vector3Stamped,"control/slip_stub",self.read_slip)
        if self.vio:
            self.listen(PoseWithCovarianceStamped,"nav/vio_correction",self.read_correction,SENSOR_QOS)
        self.out=self.create_publisher(JointState,"control/wheels",10)
        self.note=self.create_publisher(String,"control/status",10)
        self.timer=self.create_timer(.02,self.tick)

    def read_contact(self,msg):
        for c in msg.contacts:
            a,b=c.collision1.name,c.collision2.name
            kind=self.pair_kind(a,b)
            if kind=="floor":
                self.floor_seen+=1
                if self.floor_seen==1 or self.floor_seen%400==0:
                    self.contact_event.publish(String(data=json.dumps(dict(
                        kind="floor_ignored",count=self.floor_seen,pairs=(a,b),received_sim_ns=self.now()))))
            if kind=="wall" and c.positions and self.latched!="physical_wall_contact":
                hit=dict(kind="physical_wall_contact",pairs=(a,b),source_sim_ns=stamp(msg.header),
                    received_sim_ns=self.now(),points=[[p.x,p.y,p.z] for p in c.positions],
                    floor_ignored=self.floor_seen)
                self.latched="physical_wall_contact"
                self.get_logger().warning("physical_wall_contact "+json.dumps(hit))
                self.contact_event.publish(String(data=json.dumps(hit)))
                # Send the zero immediately; subsequent 50 Hz updates remain zero.
                self.last_pair=(0.,0.)
                self.out.publish(self.wheel_state(self.last_pair))
                self.note.publish(String(data=self.latched))

    def read_pose(self,msg):
        p,q=msg.pose.pose.position,msg.pose.pose.orientation
        try:
            x,y,z,w=normalized((q.x,q.y,q.z,q.w))
            if (msg.header.frame_id,msg.child_frame_id)!=(self.frame,self.child) or not all(map(math.isfinite,vec(p))):
                raise ValueError("unexpected pose")
            yaw=math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
            tilt=math.acos(max(-1.,min(1.,1-2*(x*x+y*y))))
            self.pose=self.cache(msg,(vec(p),yaw,tilt))
        except ValueError:
            self.pose=None

    def read_slip(self,msg):
        val=vec(msg.vector)
        self.slip=self.cache(msg,val) if msg.header.frame_id=="zero_stub" and val==(0.,0.,0.) else None

    def read_correction(self,msg):
        pose=msg.pose.pose
        q=pose.orientation
        try:
            x,y,z,w=normalized((q.x,q.y,q.z,q.w))
            if msg.header.frame_id!="global" or not all(map(math.isfinite,vec(pose.position))):
                raise ValueError("invalid camera correction")
            self.correction=self.cache(msg,True)
            if self.anchor is None and self.fresh(self.correction,self.age):
                heading=math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
                self.anchor=(vec(pose.position),heading)
                self.get_logger().info(f"VIO route start-frame anchored at estimated yaw {math.degrees(heading):.2f} deg")
        except ValueError:
            self.correction=None

    def tick(self):
        c=Command(status="waiting")
        if self.latched:
            c=Command(status=self.latched)
        elif self.now()>self.arm_after*1e9 and self.fresh(self.pose,self.age) and self.fresh(self.slip,self.age):
            xyz,yaw,tilt=self.pose[2]
            if not self.vio:
                c=self.route.command((*xyz[:2],yaw),self.slip[2])
            elif self.anchor is None or not self.fresh(self.correction,self.age):
                c=Command(status="no_fresh_visual_correction")
            else:
                x,y,z,heading=relative_to_start(xyz,yaw,*self.anchor)
                path_error=self.route.nearest(x,y)[3] if (self.stadium or self.corridor) else route_distance(x,y,self.route.points)
                if self.corridor:
                    sim_ns=self.now()
                    self.envelope_history.append(dict(sim_ns=sim_ns, propagated_pose_ns=self.pose[0],
                        visual_ns=self.correction[0], x_m=x, y_m=y, z_relative_m=z,
                        estimated_cross_track_m=path_error, tilt_rad=tilt,
                        propagated_age_sim_ms=(sim_ns-self.pose[0])/1e6,
                        visual_age_sim_ms=(sim_ns-self.correction[0])/1e6,
                        propagated_age_wall_ms=(time.monotonic()-self.pose[1])*1e3,
                        visual_age_wall_ms=(time.monotonic()-self.correction[1])*1e3))
                if path_error>.65 or abs(z)>.20 or tilt>.35:
                    if self.corridor and (not self.contact_stop_only or
                                           self.now()-self.last_env_log_ns>=1000000000):
                        self.last_env_log_ns=self.now()
                        reason="envelope_diagnostic_only" if self.contact_stop_only else "envelope_stop"
                        self.get_logger().warning(reason+" "+json.dumps(dict(
                            limits=dict(max_cross_track_m=.65,max_abs_relative_z_m=.20,max_tilt_rad=.35,
                                        max_freshness_seconds=self.age),
                            crossed=[name for name,on in (("cross_track",path_error>.65),("relative_z",abs(z)>.20),
                                        ("tilt",tilt>.35)) if on],
                            actual_propagated_history=list(self.envelope_history))))
                    if not self.contact_stop_only:
                        self.latched="estimate_outside_route_envelope"
                        c=Command(status=self.latched)
                if not self.latched:
                    c=self.route.command((x,y,heading),self.slip[2])
        current=self.now()
        desired=(c.left,c.right)
        if c.status=="tracking":
            desired=limit_wheel_slew(self.last_pair,desired,(current-self.last_tick)/1e9,self.slew)
        self.last_tick=current
        self.last_pair=desired
        self.out.publish(self.wheel_state(desired))
        self.note.publish(String(data=c.status))


class GazeboDrive(ExpNode):
    def __init__(self):
        super().__init__("Gazebo_motor_pairs")
        self.ctl=control_settings(self.p("control_csv",""))
        _,self.age,_=observer_settings(self.p("observer_csv",""))
        self.cmd=None
        self.listen(JointState,"control/wheels",self.read)
        self.tw=self.create_publisher(Twist,"drive/cmd_vel",10)
        self.alias=[]
        for index,uart in enumerate((0,2,3),start=1):
            self.alias.append(self.create_publisher(JointState,f"motors/controller_{index}/uart{uart}_preview",10))
        self.timer=self.create_timer(.02,self.tick)

    def read(self,msg):
        lr=wheel(msg,self.ctl.wheel_limit)
        self.cmd=self.cache(msg,lr) if lr is not None else None

    def tick(self):
        lr=self.cmd[2] if self.fresh(self.cmd,self.age) else (0.,0.)
        twist=Twist()
        twist.linear.x,twist.angular.z=bridge_twist(*lr,self.ctl.radius,self.ctl.track)
        self.tw.publish(twist)
        for out in self.alias: out.publish(self.wheel_state(lr))


class Video:
    """RGB MP4 + frame index/stamp sidecar. Does not block ROS callbacks on encoding."""
    def __init__(self,root,prefix="RGBVideo",target_width=0,compressed=False,period=0.):
        self.root=root
        self.prefix=prefix
        self.target_width=target_width
        self.compressed=compressed
        self.period_ns=round(period*1e9)
        self.last_captured=-self.period_ns
        self.sampled_out=0
        self.queue=queue.Queue(maxsize=40)
        self.proc=None
        self.shape=None
        self.failed=None
        self.accepted=0
        self.written=0
        self.dropped=0
        self.thread=threading.Thread(target=self.write,name="video-writer")
        self.thread.start()

    def add(self,m):
        t=stamp(m.header)
        if self.period_ns and t-self.last_captured<self.period_ns:
            self.sampled_out+=1
            return
        self.last_captured=t
        try:
            packet=(stamp(m.header),0,0,0,m.format,bytes(m.data)) if self.compressed else (stamp(m.header),m.width,m.height,m.step,m.encoding,bytes(m.data))
            self.queue.put_nowait(packet)
        except queue.Full:
            self.dropped+=1
        else:
            self.accepted+=1

    def write(self):
        with (self.root/(self.prefix+"_timestamps.csv")).open("w",newline="",encoding="utf-8") as stream:
            cw=csv.writer(stream)
            cw.writerow(("frame_index","ros_stamp_ns"))
            while (s:=self.queue.get()) is not None:
                if self.failed is not None:
                    self.dropped+=1
                    continue
                t,w,h,step,kind,data=s
                try:
                    if self.compressed:
                        if "jpeg" not in kind.lower() or not data.startswith(b"\xff\xd8"):
                            raise ValueError("expect JPEG from native trackhist compressed transport")
                        pix=data
                        in_args=["-f","image2pipe","-c:v","mjpeg","-r","30","-i","-"]
                    else:
                        pix=image_rgb_rows(w,h,step,kind,data)
                        in_args=["-f","rawvideo","-pix_fmt","rgb24","-s",f"{w}x{h}","-r","30","-i","-"]
                    if self.proc is None:
                        self.shape=w,h
                        self.proc=subprocess.Popen(["ffmpeg","-v","error",*in_args,"-an","-c:v","libx264",
                            "-preset","ultrafast","-threads","2","-crf","23","-pix_fmt","yuv420p","-movflags","+faststart",
                            *(["-vf",f"scale={self.target_width}:-2"] if self.target_width else []),
                            str(self.root/(self.prefix+"_log.mp4"))],stdin=subprocess.PIPE,start_new_session=True)
                    if self.shape!=(w,h):
                        raise ValueError("RGB resolution changed during recording")
                    self.proc.stdin.write(pix)
                    cw.writerow((self.written,t))
                    stream.flush()
                    self.written+=1
                except ValueError:
                    self.dropped+=1
                except OSError as exc:
                    self.failed=str(exc)
                    self.dropped+=1

    def close(self):
        self.queue.put(None)
        self.thread.join()
        if self.proc is not None:
            try: self.proc.stdin.close()
            except OSError as exc: self.failed=str(exc)
            try:
                if self.proc.wait(timeout=12):
                    self.failed=self.failed or "ffmpeg exited with an error"
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
                self.failed="ffmpeg close timed out"
        (self.root/(self.prefix+"_result.txt")).write_text(
            f"accepted={self.accepted} written={self.written} dropped={self.dropped} sampled_out={self.sampled_out} source_period_s={self.period_ns/1e9} error={self.failed}\n",
            encoding="utf-8")


class Recorder(ExpNode):
    def __init__(self):
        super().__init__("Run_logger")
        root=Path(self.p("output",""))
        self.files=[]
        period=self.p("video_sample_period_s",0.)
        media_override=os.environ.get("SIRIUS_CORRIDOR_MEDIA_PERIOD")
        if media_override and (root/"profile.txt").read_text().strip() in ("corridor_endurance","corridor_contact_endurance"):
            period=float(media_override)
            if not math.isfinite(period) or not .30<=period<=4.8:
                raise ValueError("invalid long corridor recording interval")
        self.video=Video(root,period=period) if self.p("video",True) else None
        self.tracks=Video(root,"SQRTVINS_TrackHist",960,compressed=True,period=period) if self.p("track_video",False) else None
        log_period=round(self.p("csv_sample_period_s",0.)*1e9)
        self.status=""
        self.listen(String,"control/status",lambda m:setattr(self,"status",m.data))
        def out(filename,header):
            stream=(root/filename).open("w",encoding="utf-8",newline="")
            self.files.append(stream)
            writer=csv.writer(stream)
            writer.writerow(header)
            last=-log_period
            def append(row):
                nonlocal last
                if not log_period or row[0]-last>=log_period:
                    writer.writerow(row)
                    last=row[0]
            return append
        def pose_data(m,p): return (stamp(m.header),m.header.frame_id,*vec(p.position),
            *vec(p.orientation),p.orientation.w)
        hdr=("stamp_ns","frame_id","x_m","y_m","z_m","qx","qy","qz","qw")
        gt=out("Gazebo_ground_truth.csv",hdr)
        self.listen(Odometry,"diagnostic/ground_truth",lambda m:gt(pose_data(m,m.pose.pose)),SENSOR_QOS)
        if self.p("vio",True):
            od=out("SQRTVINS_propagated.csv",hdr)
            co=out("SQRTVINS_pose.csv",hdr)
            self.listen(Odometry,"nav/selected",lambda m:od(pose_data(m,m.pose.pose)),SENSOR_QOS)
            self.listen(PoseWithCovarianceStamped,"nav/vio_correction",lambda m:co(pose_data(m,m.pose.pose)),SENSOR_QOS)
        for stream in ("sensors/imu","nav/imu_filtered"):
            fn="IMU_log.csv" if stream.startswith("sensors") else "IMU_filtered.csv"
            log=out(fn,("stamp_ns","wx_rad_s","wy_rad_s","wz_rad_s","ax_m_s2","ay_m_s2","az_m_s2"))
            self.listen(Imu,stream,lambda m,log=log:log((stamp(m.header),*vec(m.angular_velocity),*vec(m.linear_acceleration))),SENSOR_QOS)
        ob=out("Observer_log.csv",("stamp_ns","alpha_rad","lambda_r","lambda_l","source"))
        self.listen(Vector3Stamped,"control/slip_stub",lambda m:ob((stamp(m.header),*vec(m.vector),m.header.frame_id)))
        ctrl=out("Control_log.csv",("stamp_ns","left_rad_s","right_rad_s","latest_status"))
        self.listen(JointState,"control/wheels",lambda m:ctrl((stamp(m.header),*m.velocity,self.status)))
        if self.video:
            self.listen(Image,"sensors/rgb/image",self.video.add,SENSOR_QOS)
        if self.tracks:
            self.listen(CompressedImage,"/ov_srvins/trackhist/compressed",self.tracks.add,SENSOR_QOS)

    def destroy_node(self):
        for f in self.files: f.close()
        if self.video: self.video.close()
        if self.tracks: self.tracks.close()
        return super().destroy_node()


class StereoFaultGate(ExpNode):
    """Deliberate test-only loss of right images at the estimator ingress."""
    def __init__(self):
        super().__init__("stereo_fault_gate")
        self.until_ns=round(float(self.p("until_s",0.))*1e9)
        if self.until_ns <= 0:
            raise ValueError("positive fault trigger required")
        self.out=self.create_publisher(Image,"fault/nav_right/image",10)
        self.listen(Image,"sensors/nav_right/image",self.forward,SENSOR_QOS)

    def forward(self,msg):
        if stamp(msg.header)<self.until_ns:
            self.out.publish(msg)


def spin(cls):
    rclpy.init()
    node=None
    try:
        node=cls()
        rclpy.spin(node)
    except (KeyboardInterrupt,ExternalShutdownException):
        pass
    finally:
        if node: node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()


def filter_imu(): spin(FilterIMU)
def observer(): spin(Observer)
def controller(): spin(Controller)
def gazebo_drive(): spin(GazeboDrive)
def record_run(): spin(Recorder)

def stereo_fault_gate(): spin(StereoFaultGate)
