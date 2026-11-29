from pathlib import Path
import csv,json,signal,time
import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.qos import qos_profile_sensor_data
from rclpy.node import Node
rclpy.init(); node=Node('batch_pose_recorder')
stop=False
def finish(signum, frame):
 global stop
 stop=True
signal.signal(signal.SIGTERM,finish)
with Path('trajectory.csv').open('w',newline='') as out:
 w=csv.writer(out);w.writerow(['stamp_ns','x_m','y_m','z_m','qx','qy','qz','qw'])
 def capture(m):
  p=m.pose.pose.position;q=m.pose.pose.orientation
  w.writerow([m.header.stamp.sec*10**9+m.header.stamp.nanosec,p.x,p.y,p.z,q.x,q.y,q.z,q.w])
 node.create_subscription(PoseWithCovarianceStamped,'/sirius_vio/poseimu',capture,qos_profile_sensor_data)
 Path('watch-ready').touch()
 while not stop and rclpy.ok():rclpy.spin_once(node,timeout_sec=.2)
node.destroy_node();rclpy.try_shutdown()
