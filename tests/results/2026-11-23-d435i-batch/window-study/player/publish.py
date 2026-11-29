#!/usr/bin/env python3
"""Replay one saved stereo walk in RViz on the local ROS graph."""
import csv
import json
import os
import struct
import time
from bisect import bisect_right
from pathlib import Path

import cv2
import numpy as np
import rclpy
from geometry_msgs.msg import Point, PoseStamped, TransformStamped
from nav_msgs.msg import Path as RosPath
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile
from sensor_msgs.msg import Image
from std_msgs.msg import String
from tf2_ros.static_transform_broadcaster import StaticTransformBroadcaster
from visualization_msgs.msg import Marker, MarkerArray

FRAME = 'first_walk_odom'
ROOT = Path(__file__).resolve().parent
ORIGIN = 1795437180.4685376
DURATION = 356.967144

def stamp(header, t):
    value = int(round(t * 1e9))
    header.stamp.sec, header.stamp.nanosec = divmod(value, 10**9)
    header.frame_id = FRAME

def pose(t, xyz, q):
    msg = PoseStamped()
    stamp(msg.header, t)
    msg.pose.position = Point(x=float(xyz[0]), y=float(xyz[1]), z=float(xyz[2]))
    msg.pose.orientation.x, msg.pose.orientation.y, msg.pose.orientation.z, msg.pose.orientation.w = map(float, q)
    return msg

def camera_index(file):
    file.seek(0, 2); total=file.tell(); file.seek(0)
    times, offsets = [], []
    while file.tell() < total:
        header = file.read(9)
        if len(header) != 9: raise ValueError('Truncated record header')
        kind, t = struct.unpack('<cd', header)
        if kind == b'C':
            times.append(t); offsets.append(file.tell()); size = 614400
        elif kind == b'I': size = 48
        else: raise ValueError('Invalid stereo recording')
        file.seek(size, 1)
    if file.tell()!=total or len(times)<2: raise ValueError('Incomplete stereo stream')
    return times, offsets

class Player(Node):
    def __init__(self):
        super().__init__('first_walk_player')
        with (ROOT/'first-walk-trajectory.csv').open() as src:
            rows = list(csv.DictReader(src))
        self.ts = np.array([float(r['stamp_s']) for r in rows])
        self.xyz = np.array([[float(r[k]) for k in ('x_m','y_m','z_m')] for r in rows])
        assert np.isfinite(self.xyz).all() and (np.diff(self.ts)>0).all()
        self.xyz -= self.xyz[0].copy()
        quats = [[float(r[k]) for k in ('qx','qy','qz','qw')] for r in rows]
        self.t, self.rate, self.playing = 0., 1., False
        resume=ROOT/'resume-once.json'
        if resume.exists():
            previous=json.loads(resume.read_text());resume.unlink()
            self.rate=float(previous['rate']);self.playing=bool(previous['playing'])
            self.t=float(previous['time_s'])
        self.wall = time.monotonic()
        latched = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)
        self.path = self.create_publisher(RosPath, '/first_walk/path', latched)
        self.markers = self.create_publisher(MarkerArray, '/first_walk/markers', 1)
        self.status = self.create_publisher(String, '/first_walk/player/status', 1)
        self.images = self.create_publisher(Image, '/first_walk/stereo', 1)
        self.tf = StaticTransformBroadcaster(self)
        trans = TransformStamped(); trans.header.frame_id=FRAME; trans.child_frame_id='walk_start'
        trans.header.stamp = self.get_clock().now().to_msg(); trans.transform.rotation.w=1.
        self.tf.sendTransform(trans)
        self.full = RosPath(); self.full.header.frame_id=FRAME
        self.full.poses=[pose(t,p,q) for t,p,q in zip(self.ts,self.xyz,quats)]
        self.full.header.stamp=self.full.poses[-1].header.stamp
        self.path.publish(self.full)
        self.create_subscription(String,'/first_walk/player/command',self.on_command,10)
        self.create_timer(.1,self.tick)
        self.file = (ROOT.parent/'full.bin').open('rb')
        self.cam_t, self.offsets = camera_index(self.file)
        self.current_image = -1
        self.last_subs = -1
        self.static_markers = []
        for i,where,text,color in [(0,self.xyz[0],'START',(0.40,0.94,0.45)),(1,self.xyz[-1],'FINISH',(1.0,.47,.23))]:
            self.static_markers.append(self.marker(i,Marker.SPHERE,where,1.1,color))
            tag=self.marker(i+2,Marker.TEXT_VIEW_FACING,where+np.array([0,2.0,1.0]),1.45,color)
            tag.text=text;self.static_markers.append(tag)
        self.get_logger().info(f'Loaded {len(rows)} positions and {len(self.cam_t)} stereo pairs')

    def marker(self,id_,type_,p,size,color):
        m=Marker();m.header.frame_id=FRAME;m.ns='walk';m.id=id_;m.type=type_
        m.action=Marker.ADD;m.pose.position=Point(x=float(p[0]),y=float(p[1]),z=float(p[2]))
        m.pose.orientation.w=1.;m.scale.x=m.scale.y=m.scale.z=float(size)
        m.color.r,m.color.g,m.color.b=map(float,color);m.color.a=1.
        return m

    def on_command(self,msg):
        try:
            c=json.loads(msg.data);op=c['action']
            if op=='play':
                if self.t>=DURATION:self.t=0.
                self.playing=True
            elif op=='pause':self.playing=False
            elif op=='restart':self.t=0.; self.playing=True
            elif op=='seek':self.t=float(np.clip(float(c['value']),0,DURATION))
            elif op=='rate' and 0.1<=float(c['value'])<=8:self.rate=float(c['value'])
            self.wall=time.monotonic()
        except (KeyError,ValueError,TypeError):
            self.get_logger().warning('Ignored invalid playback control')

    def tick(self):
        now=time.monotonic()
        if self.playing:
            self.t=min(DURATION,self.t+(now-self.wall)*self.rate)
            if self.t>=DURATION:self.playing=False
        self.wall=now
        ts=ORIGIN+self.t
        i=bisect_right(self.ts,ts)-1
        marks=list(self.static_markers)
        live=self.marker(4,Marker.SPHERE,self.xyz[max(i,0)],1.35,(1.,.86,.24))
        if i<0:live.action=Marker.DELETE
        marks.append(live)
        self.markers.publish(MarkerArray(markers=marks))
        subscribers=self.path.get_subscription_count()
        if subscribers>self.last_subs:self.path.publish(self.full)
        self.last_subs=subscribers
        idx=max(0,min(len(self.cam_t)-1,bisect_right(self.cam_t,ts)-1))
        if self.images.get_subscription_count() and (idx!=self.current_image or now-getattr(self,'last_image',0)>1.5):
            self.file.seek(self.offsets[idx]);a=np.frombuffer(self.file.read(614400),np.uint8).reshape(2,480,640)
            im=cv2.resize(np.hstack((a[0],a[1])),(720,270),interpolation=cv2.INTER_AREA)
            m=Image();stamp(m.header,self.cam_t[idx]);m.header.frame_id='camera_infra1_optical_frame';m.encoding='mono8';m.height,m.width=im.shape;m.step=m.width;m.data=im.tobytes()
            self.images.publish(m);self.current_image=idx;self.last_image=now
        status=String();status.data=json.dumps(dict(time_s=round(self.t,3),duration_s=DURATION,rate=self.rate,playing=self.playing,pose_index=i,stereo_pair=idx));self.status.publish(status)

if __name__=='__main__':
    cv2.setNumThreads(1);rclpy.init();node=Player()
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:node.destroy_node();rclpy.try_shutdown()
