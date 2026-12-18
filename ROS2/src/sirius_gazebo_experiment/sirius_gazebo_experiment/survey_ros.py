"""Optional survey aid for the Sirius Gazebo corridor / recorded sensor replay."""
import collections
import copy
import csv
import json
import math
from pathlib import Path
import numpy as np
import cv2
import rclpy
from rclpy.executors import ExternalShutdownException
from nav_msgs.msg import Odometry
from sensor_msgs.msg import Image,CameraInfo
from geometry_msgs.msg import PoseWithCovarianceStamped
from std_msgs.msg import String

from .nodes import ExpNode,SENSOR_QOS,stamp,vec,normalized
from .logic import relative_to_start
from .survey import BoundedAid,DICT_NAME,landmark_map,pnp_observation


class SurveyAid(ExpNode):
    def __init__(self):
        super().__init__("SurveyedLandmarkAid")
        if not self.get_parameter("use_sim_time").value:
            raise ValueError("This experimental node only runs under the Gazebo or bag clock")
        self.raw=collections.deque(maxlen=360)
        self.anchor=None
        self.image=None
        self.last_image_ns=0
        self.last_raw_ns=0
        self.K=None
        self.D=None
        self.model=BoundedAid()
        self.landmarks=landmark_map()
        self.dictionary=cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco,DICT_NAME))
        # Use the distribution detector API without constructing a bare wrapper.
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        if hasattr(cv2.aruco,"detectMarkers"):
            self.detect=lambda image:cv2.aruco.detectMarkers(image,self.dictionary)
        else:
            self.detector=cv2.aruco.ArucoDetector(self.dictionary)
            self.detect=self.detector.detectMarkers
        self.out=self.create_publisher(Odometry,"/sirius_gz/nav/surveyed",20)
        self.events=self.create_publisher(String,"/sirius_gz/diagnostic/surveyed_observation",10)
        self.listen(Odometry,"/ov_srvins/odomimu",self.read_raw,SENSOR_QOS)
        self.listen(PoseWithCovarianceStamped,"/ov_srvins/poseimu",self.initial_frame,SENSOR_QOS)
        self.listen(Image,"/sirius_gz/sensors/nav_left/image",self.read_image,SENSOR_QOS)
        self.listen(CameraInfo,"/sirius_gz/sensors/nav_left/camera_info",self.info,SENSOR_QOS)
        out=Path(self.p("output",""))
        self.log=(out/"survey_observations.jsonl").open("w",encoding="utf-8",buffering=1)
        self.pose=(out/"survey_pose.csv").open("w",newline="",encoding="utf-8")
        self.csv=csv.writer(self.pose);self.csv.writerow(("stamp_ns","raw_x_m","raw_y_m","raw_yaw_rad",
            "corrected_x_m","corrected_y_m","corrected_yaw_rad","correction_x_m","correction_y_m","correction_yaw_rad","fresh_survey"))
        self.last_logged=0
        self.accept_count=0
        self.create_timer(.05,self.observe)

    def pose_data(self,p):
        x,y,z,w=normalized((p.orientation.x,p.orientation.y,p.orientation.z,p.orientation.w))
        angle=math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
        xyz=vec(p.position)
        if not all(map(math.isfinite,(*xyz,angle))):raise ValueError("non-finite pose")
        return xyz,angle,(x,y,z,w)

    def initial_frame(self,msg):
        if self.anchor is not None or msg.header.frame_id!="global":return
        try:
            x,h,_=self.pose_data(msg.pose.pose)
            if 0<=self.now()-stamp(msg.header)<=250000000:
                self.anchor=(x,h)
        except ValueError:pass

    def info(self,msg):
        K=np.array(msg.k).reshape((3,3));D=np.array(msg.d)
        if msg.width==640 and msg.height==480 and np.isfinite(K).all() and D.size<=8 and (
             np.max(np.abs(np.array([K[0,0],K[1,1],K[0,2],K[1,2]])-np.array([430,430,320,240])))<2.):
            self.K,self.D=K,D

    def read_image(self,msg):
        t=stamp(msg.header)
        if t>self.last_image_ns and msg.width==640 and msg.height==480 and msg.encoding in ("mono8","8UC1"):
            self.image=msg

    def read_raw(self,msg):
        if (msg.header.frame_id,msg.child_frame_id)!=("global","imu"):return
        t=stamp(msg.header)
        if t<=self.last_raw_ns or self.now()-t>250000000:return
        try:xyz,h,quat=self.pose_data(msg.pose.pose)
        except ValueError:return
        self.last_raw_ns=t
        if self.anchor is None:
            self.out.publish(msg)
            return
        a,b,_,angle=relative_to_start(xyz,h,*self.anchor)
        self.raw.append((t,(a,b,angle)))
        delta,fresh=self.model.tick(t/1e9)
        if np.linalg.norm(delta)>1e-12:
            m=copy.deepcopy(msg)
            px,py,_=xyz
            ca,sa=math.cos(self.anchor[1]),math.sin(self.anchor[1])
            m.pose.pose.position.x=px+ca*delta[0]-sa*delta[1]
            m.pose.pose.position.y=py+sa*delta[0]+ca*delta[1]
            x,y,z,w=quat
            c,s=math.cos(delta[2]/2),math.sin(delta[2]/2)
            v=m.pose.pose.orientation
            v.x,v.y,v.z,v.w=c*x-s*y,c*y+s*x,c*z+s*w,c*w-s*z
            self.out.publish(m)
        else:
            self.out.publish(msg)
        if t-self.last_logged>=50000000:
            self.last_logged=t
            self.csv.writerow((t,a,b,angle,a+delta[0],b+delta[1],angle+delta[2],*delta,int(fresh)))

    def observe(self):
        if self.image is None or self.K is None or not self.raw:return
        msg=self.image
        t=stamp(msg.header)
        if t-self.last_image_ns<180000000:return
        if self.raw[-1][0]+7000000<t:return  # wait briefly for corresponding odometry
        self.last_image_ns=t
        q=min(self.raw,key=lambda row:abs(row[0]-t))
        age=self.now()-t
        log=dict(stamp_ns=t,odom_skew_ms=(q[0]-t)/1e6,image_age_ms=age/1e6)
        if abs(q[0]-t)>14000000 or not 0<=age<=250000000:
            log["status"]="stamp_age_or_skew"
        else:
            try:
                image=np.frombuffer(bytes(msg.data),dtype=np.uint8).reshape(msg.height,msg.step)[:,:msg.width]
                image=np.ascontiguousarray(image)
                corners,ids,_=self.detect(image)
                if corners:
                    for p in corners:
                        if (np.min(p[:,:,0])>=4 and np.max(p[:,:,0])<image.shape[1]-4 and
                                np.min(p[:,:,1])>=4 and np.max(p[:,:,1])<image.shape[0]-4):
                            cv2.cornerSubPix(image,p,(3,3),(-1,-1),
                                (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_MAX_ITER,25,.025))
                if ids is None:
                    log["status"]="missing_tags"
                else:
                    log["detected"]=[int(v) for v in ids.flatten()]
                    p,status=pnp_observation(self.landmarks,ids.flatten(),corners,self.K,self.D)
                    log["status"]=status
                    if p is not None:
                        log.update(observation=p,raw=list(q[1]))
                        log["status"]=self.model.candidate(t/1e9,q[1],p)
                        if log["status"]=="accepted":
                            self.accept_count+=1
                            if self.accept_count==1 or self.accept_count%100==0:
                                self.get_logger().info(f"Camera-derived survey accepted {self.accept_count}: "
                                    f"tags {p['ids']} at sim {t/1e9:.3f}s; {p['reproj_rms_px']:.3f}px")
            except (ValueError,cv2.error,np.linalg.LinAlgError):
                log["status"]="bad_image_or_numerics"
        payload=json.dumps(log,separators=(",",":"))
        self.log.write(payload+"\n")
        self.events.publish(String(data=payload))

    def close(self):
        self.log.close();self.pose.close()


def main():
    rclpy.init()
    node=SurveyAid()
    try:rclpy.spin(node)
    except (KeyboardInterrupt,ExternalShutdownException):pass
    finally:
        node.close();node.destroy_node()
        if rclpy.ok():rclpy.shutdown()
