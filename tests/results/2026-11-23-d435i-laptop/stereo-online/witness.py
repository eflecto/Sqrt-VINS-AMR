"""Read independent DDS delivery counters for both diagnostic topics."""
import json
import time

import rclpy
from diagnostic_msgs.msg import DiagnosticArray
from geometry_msgs.msg import PoseStamped


rclpy.init()
node=rclpy.create_node("stereo_diagnostic_topic_witness")
counts={"pose":0,"quality":0,"states":{}}
def pose(m):
    counts["pose"]+=1
    counts["last_frame"]=m.header.frame_id
def quality(m):
    counts["quality"]+=1
    label=m.status[0].message
    counts["states"][label]=counts["states"].get(label,0)+1
node.create_subscription(PoseStamped,"/sirius/stereo_diag/pose",pose,30)
node.create_subscription(DiagnosticArray,"/sirius/stereo_diag/quality",quality,30)
try:
    rclpy.spin(node)
except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):
    pass
finally:
    print(json.dumps(counts))
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
