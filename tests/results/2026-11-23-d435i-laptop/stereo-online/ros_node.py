"""Read-only stereo VO diagnostic. Publishes a pose and quality for a synchronized IR pair."""
import argparse
import csv
import json
from pathlib import Path
import time

import numpy as np
import rclpy
from diagnostic_msgs.msg import DiagnosticArray,DiagnosticStatus,KeyValue
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from rclpy.qos import QoSProfile,ReliabilityPolicy
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import Image

from replay import HEADER,fields
from stereo_vo import StereoOdometry


class StereoDiagnostic(Node):
    def __init__(self,out,features,threads):
        super().__init__("stereo_vo_diagnostic")
        self.estimator=StereoOdometry(features,threads)
        self.pending={}
        self.received=[0,0]
        self.evicted=0
        self.pairs=0
        self.valid=0
        self.origin=None
        qos=QoSProfile(depth=4,reliability=ReliabilityPolicy.BEST_EFFORT)
        topics=["/camera/camera/infra1/image_rect_raw","/camera/camera/infra2/image_rect_raw"]
        self.inputs=[self.create_subscription(Image,name,lambda msg,k=i:self.receive(k,msg),qos) for i,name in enumerate(topics)]
        self.poses=self.create_publisher(PoseStamped,"/sirius/stereo_diag/pose",10)
        self.quality=self.create_publisher(DiagnosticArray,"/sirius/stereo_diag/quality",10)
        self.file=out.open("w",newline="")
        self.log=csv.writer(self.file)
        self.log.writerow(HEADER)

    def receive(self,k,msg):
        self.received[k]+=1
        stamp=msg.header.stamp.sec*10**9+msg.header.stamp.nanosec
        if msg.encoding.lower() not in ("8uc1","mono8","y8") or (msg.width,msg.height)!=(640,480) or msg.step<640:
            self.get_logger().error("Unexpected rectified IR format")
            return
        images=self.pending.setdefault(stamp,[None,None])
        images[k]=np.frombuffer(msg.data,dtype=np.uint8).reshape(480,msg.step)[:,:640]
        while len(self.pending)>6:
            del self.pending[min(self.pending)]
            self.evicted+=1
        if any(x is None for x in images):
            return
        self.pending.pop(stamp,None)
        ts=stamp*1.e-9
        if self.origin is None:
            self.origin=(ts,time.perf_counter())
        r=self.estimator.step(ts,*images)
        elapsed=time.perf_counter()-self.origin[1]
        lag=(elapsed-(ts-self.origin[0]))*1000
        self.pairs+=1
        frame=f"stereo_origin_optical_{max(r.segment,0)}"
        if r.pose is not None:
            pose=PoseStamped()
            pose.header.stamp=msg.header.stamp
            pose.header.frame_id=frame
            p=pose.pose.position
            p.x,p.y,p.z=(float(x) for x in r.pose[:3,3])
            q=pose.pose.orientation
            q.x,q.y,q.z,q.w=(float(x) for x in Rotation.from_matrix(r.pose[:3,:3]).as_quat())
            self.poses.publish(pose)
            self.valid+=1
        state=DiagnosticStatus()
        state.name="sirius/stereo_visual_odometry"
        state.hardware_id="D435i_947122071240"
        state.message=r.status
        state.level=DiagnosticStatus.OK if r.pose is not None else DiagnosticStatus.WARN
        values={"segment":r.segment,"inliers":r.inliers,"tracked":r.tracked,"median_reprojection_px":r.reprojection_px,
                "new_keyframe":r.keyframe,"compute_ms":r.compute_ms,"relative_replay_lag_ms":lag,
                "evicted_unpaired":self.evicted}
        state.values=[KeyValue(key=k,value=str(v)) for k,v in values.items()]
        status=DiagnosticArray()
        status.header.stamp=msg.header.stamp
        status.header.frame_id=frame
        status.status=[state]
        self.quality.publish(status)
        self.log.writerow(fields(r,lag))
        if self.pairs%60==0:
            self.file.flush()


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--features",type=int,default=430)
    ap.add_argument("--threads",type=int,default=2)
    params,ros_args=ap.parse_known_args()
    rclpy.init(args=ros_args)
    node=StereoDiagnostic(params.out,params.features,params.threads)
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):
        pass
    finally:
        node.file.close()
        print(json.dumps({"received":node.received,"pairs":node.pairs,"valid_pose":node.valid,
                          "unpaired_evicted":node.evicted,"unpaired_remaining":len(node.pending)}))
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__=="__main__":
    main()
