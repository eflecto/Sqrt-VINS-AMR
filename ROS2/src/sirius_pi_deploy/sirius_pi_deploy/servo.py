"""ROS 2 with wall/steady time, independent from browser or navigation clocks."""
import json
import math
import os
from pathlib import Path
import threading
import time

import rclpy
from rclpy.node import Node
from rclpy.clock import Clock,ClockType
from rclpy.qos import qos_profile_sensor_data
from rclpy.executors import ExternalShutdownException
from geometry_msgs.msg import PoseWithCovarianceStamped
from sensor_msgs.msg import CameraInfo,Image,Imu
from std_msgs.msg import Int16MultiArray,String,UInt8MultiArray
from sirius_motors.protocol import encode_command

from .bench import BenchPorts,read_local_bench
from .guard import DriveGuard
from .panel import BoundedHTTP,load_token

ROLE_NAMES=('uart0','uart2','uart3')
IMU_TOPIC='/camera/camera/imu'
INFO_TOPICS=tuple('/camera/camera/infra'+str(i)+'/camera_info' for i in (1,2))
IMAGE_TOPICS=tuple('/camera/camera/infra'+str(i)+'/image_rect_raw' for i in (1,2))
VIO_TOPIC='/ov_srvins/poseimu'


def ns(m): return m.header.stamp.sec*1_000_000_000+m.header.stamp.nanosec


class Pilot(Node):
    def __init__(self):
        super().__init__('sirius_pi_pilot',namespace='sirius_pi')
        if self.get_parameter('use_sim_time').value:
            raise ValueError('Pi pilot never accepts simulated time')
        val=lambda k,v:self.declare_parameter(k,v).value
        mode=val('mode','preview')
        limit=val('limit',150)
        self.guard=DriveGuard(mode,limit)
        self.latest={}
        self.geom={}
        self.camera_ok=val('camera_profile_checked',False)
        self.expected_k=val('expected_intrinsics',[384.845703125,384.845703125,315.533721924,242.486587524])
        self.expected_base=val('expected_stereo_base_m',.05033440515399)
        if len(self.expected_k)!=4 or not all(math.isfinite(v) for v in self.expected_k) or not .01<self.expected_base<.2:
            raise ValueError('camera audit intrinsics or baseline invalid')
        self.latest_pose=None
        self.last_pair=0.
        self.images={}
        self.ports=None
        self.log=None
        self.http=None
        # Create every non-hardware resource first. If binding/logging fails no
        # physical port has been contacted.
        key=load_token(val('token_file','~/.config/sirius/operator.token'))
        log=val('events_log','')
        if log:
            path=Path(log).expanduser()
            path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            self.log=path.open('x',encoding='utf-8',buffering=1)
        self._previous=None
        self._last_event=0.
        self._last_tick=None
        self.actual=self.create_publisher(Int16MultiArray,'command',1)
        self.status=self.create_publisher(String,'status',3)
        self.previews=[self.create_publisher(UInt8MultiArray,name+'/preview',1) for name in ROLE_NAMES]
        for j,topic in enumerate(IMAGE_TOPICS):
            self.create_subscription(Image,topic,lambda m,i=j:self.image(i,m),qos_profile_sensor_data)
        for j,topic in enumerate(INFO_TOPICS):
            self.create_subscription(CameraInfo,topic,lambda m,i=j:self.info(i,m),qos_profile_sensor_data)
        self.create_subscription(Imu,IMU_TOPIC,self.imu,qos_profile_sensor_data)
        self.create_subscription(PoseWithCovarianceStamped,VIO_TOPIC,self.pose,qos_profile_sensor_data)
        st=Clock(clock_type=ClockType.STEADY_TIME)
        self.tick_timer=self.create_timer(.025,self.tick,clock=st)
        self.stat_timer=self.create_timer(.20,self.diag, clock=st)
        self.http=BoundedHTTP(val('bind','127.0.0.1'),val('port',8765),key,self.guard)
        try:
            if mode=='lifted_bench':
                if self.http.ip!='127.0.0.1' and os.environ.get('SIRIUS_CONFIRM_AP_WHEELS_CLEAR')!='YES':
                    raise ValueError('phone control on the lifted bench needs additional local AP acknowledgement')
                if not self.camera_ok:
                    raise ValueError('physical lifted-bench mode requires the calibrated camera launch')
                self.ports=BenchPorts(read_local_bench(val('bench_manifest','')))
                self.ports.open()
                self.guard.hardware(True)
            thread=threading.Thread(target=self.http.serve_forever,kwargs={'poll_interval':.08},daemon=True)
            thread.start()
        except BaseException:
            self.http.server_close()
            if self.ports is not None: self.ports.stop()
            raise
        self.get_logger().info(f'{mode}: http://{self.http.ip}:{self.http.server_port}/; initially disarmed')

    def stamp_fresh(self,key,value,ms=250):
        check=self.get_clock().now().nanoseconds
        dt=check-value
        last=self.latest.get(key)
        if not value or not -20_000_000 <= dt <= ms*1_000_000 or (last and value<=last[0]):
            return False
        self.latest[key]=(value,time.monotonic())
        return True

    def image(self,i,m):
        if m.width!=640 or m.height!=480 or m.encoding not in ('mono8','8UC1'):
            self.images.clear()
            self.last_pair=0.
            return
        if self.stamp_fresh('image'+str(i),ns(m)):
            self.images[i]=ns(m)
            if len(self.images)==2 and abs(self.images[0]-self.images[1])<=2_000_000:
                self.last_pair=time.monotonic()

    def info(self,i,m):
        k=[m.k[j] for j in (0,4,2,5)]
        t=ns(m)
        disparity_ok=(abs(m.p[3])<=.5 if i==0 else m.p[0]>1 and
                      abs(-m.p[3]/m.p[0]-self.expected_base)<.0006)
        self.geom[i]=(m.width==640 and m.height==480 and len(m.d)>=4 and
                      all(math.isfinite(x) and abs(x)<.004 for x in m.d)
                      and bool(t) and disparity_ok and
                      max(abs(x-y) for x,y in zip(k,self.expected_k))<1.5)

    def imu(self,m):
        a,w=m.linear_acceleration,m.angular_velocity
        if all(math.isfinite(v) for v in (a.x,a.y,a.z,w.x,w.y,w.z)):
            self.stamp_fresh('imu',ns(m))

    def pose(self,m):
        p,q=m.pose.pose.position,m.pose.pose.orientation
        if (m.header.frame_id=='global' and all(math.isfinite(x) for x in (p.x,p.y,p.z,q.x,q.y,q.z,q.w))
                and .98<=q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w<=1.02
                and self.stamp_fresh('visual',ns(m))):
            self.latest_pose=(p.x,p.y,p.z,q.x,q.y,q.z,q.w)
        else:
            self.latest.pop('visual',None)

    def nav(self):
        now=time.monotonic()
        wall=self.get_clock().now().nanoseconds
        return (self.camera_ok and self.geom=={0:True,1:True}
                and now-self.last_pair<.25
                and all(k in self.latest and 0<=now-self.latest[k][1]<.25
                        and -20_000_000 <= wall-self.latest[k][0]<=250_000_000 for k in ('imu','visual')))

    def tick(self):
        t=time.monotonic()
        if self._last_tick is not None and t-self._last_tick>.15:
            self.guard.timer_gap()
        self._last_tick=t
        self.guard.nav(self.nav())
        f=self.guard.step()
        if self.ports is not None and self.ports.ready and not self.ports.write(f.left,f.right):
            self.guard.hardware(False)
            f=self.guard.step()
        self.actual.publish(Int16MultiArray(data=[f.left,f.right]))
        for pub in self.previews:
            pub.publish(UInt8MultiArray(data=list(encode_command(f.left,f.right))))

    def diag(self):
        q=self.guard.status()
        q.update(camera_geometry_ok=self.geom=={0:True,1:True},camera_enabled=self.camera_ok,
                 visual_pose=self.latest_pose if self.nav() else None)
        self.status.publish(String(data=json.dumps(q,separators=(',',':'))))
        now=time.monotonic()
        if self.log is not None and (q['state']!=self._previous or now-self._last_event>1):
            self.log.write(json.dumps(dict(q,ros_ns=self.get_clock().now().nanoseconds),separators=(',',':'))+'\n')
            self._previous,self._last_event=q['state'],now

    def stop(self):
        self.guard.shutdown()
        if self.ports is not None: self.ports.stop()
        if self.http is not None:
            self.http.shutdown()
            self.http.server_close()
        if self.log is not None: self.log.close()


def main():
    rclpy.init()
    node=None
    try:
        node=Pilot()
        rclpy.spin(node)
    except (KeyboardInterrupt,ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.stop()
            node.destroy_node()
        if rclpy.ok(): rclpy.shutdown()
