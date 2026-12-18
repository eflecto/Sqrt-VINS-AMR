"""Run alongside the explicit sqrtvins/fault_drop_right_after_s:=9 launch."""
import math
import time
import rclpy
from rclpy.qos import qos_profile_sensor_data as qos
from nav_msgs.msg import Odometry
from geometry_msgs.msg import PoseWithCovarianceStamped, Twist
from sensor_msgs.msg import Image, Imu, JointState
from std_msgs.msg import String
from rosgraph_msgs.msg import Clock


def stamp(st):
    return st.sec+st.nanosec*1e-9


def main():
    rclpy.init()
    n=rclpy.create_node("sirius_stereo_fault_witness")
    d={}
    z="/sirius_gz/"
    gt=[]
    seen_motion=set()
    def value(k,v):
        d[k]=v
    def pose(m):
        p=m.pose.pose.position
        gt.append((stamp(m.header.stamp),p.x,p.y))
    def pair(k,m):
        lr=list(m.velocity)
        if any(abs(x)>1e-5 for x in lr): seen_motion.add(k)
        d[k]=lr
    n.create_subscription(Clock,"/clock",lambda m:value("clock",stamp(m.clock)),qos)
    n.create_subscription(Odometry,z+"diagnostic/ground_truth",pose,qos)
    n.create_subscription(Imu,z+"nav/imu_filtered",lambda m:value("imu",stamp(m.header.stamp)),qos)
    n.create_subscription(Image,z+"sensors/nav_right/image",lambda m:value("raw",stamp(m.header.stamp)),qos)
    n.create_subscription(Image,z+"fault/nav_right/image",lambda m:value("gated",stamp(m.header.stamp)),qos)
    n.create_subscription(PoseWithCovarianceStamped,"/ov_srvins/poseimu",lambda m:value("visual",stamp(m.header.stamp)),qos)
    n.create_subscription(Odometry,"/ov_srvins/odomimu",lambda m:value("propagated",stamp(m.header.stamp)),qos)
    n.create_subscription(String,z+"control/status",lambda m:value("status",m.data),qos)
    n.create_subscription(Twist,z+"drive/cmd_vel",lambda m:value("twist",(m.linear.x,m.angular.z)),qos)
    outs={f"uart{u}" for u in (0,2,3)}
    for i,u in enumerate((0,2,3),1):
        n.create_subscription(JointState,z+f"motors/controller_{i}/uart{u}_preview",lambda m,u=u:pair(f"uart{u}",m),qos)
    wall_until=time.monotonic()+100
    try:
        while time.monotonic()<wall_until and d.get("clock",0)<10.8:
            rclpy.spin_once(n,timeout_sec=.05)
        print(dict(d,motion=sorted(seen_motion),samples=len(gt)),flush=True)
        assert d.get("clock",0)>=10.8,"simulation did not reach post-cut window"
        assert seen_motion==outs,"no pre-cut motion on every controller"
        assert d.get("imu",0)>10.6 and d.get("raw",0)>10.6 and d.get("propagated",0)>10.6,"IMU/propagation or Gazebo ended, not camera-only fault"
        assert 8.5<d.get("gated",0)<9.0 and 8.5<d.get("visual",0)<9.25,"expected only right camera to be cut"
        assert d.get("status")=="no_fresh_visual_correction",d.get("status")
        assert d.get("twist")==(0.,0.) and all(d.get(k)==[0.,0.] for k in outs)
        pre=[m for m in gt if 5.2<m[0]<8.9]; after=[m for m in gt if m[0]>10.2]
        assert len(pre)>20 and math.dist(pre[0][1:],pre[-1][1:])>.4
        assert len(after)>20 and all(math.dist(after[0][1:],m[1:])<.03 for m in after)
    finally:
        n.destroy_node()
        if rclpy.ok(): rclpy.shutdown()


if __name__=="__main__": main()
