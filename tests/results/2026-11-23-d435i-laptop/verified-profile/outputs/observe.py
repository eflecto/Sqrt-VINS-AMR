import json,signal,time,sys
from pathlib import Path
import rclpy,numpy as np
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
rclpy.init();node=Node('stereo_position_audit');samples={'pose':[],'odom':[]}
def cb(label):
    def capture(m):
        p=m.pose.pose.position;t=m.header.stamp.sec+m.header.stamp.nanosec*1e-9
        samples[label].append((t,p.x,p.y,p.z))
    return capture
for label,topic,typ in [('pose','poseimu',PoseWithCovarianceStamped),('odom','odomimu',Odometry)]:
    node.create_subscription(typ,'/sirius_vio/'+topic,cb(label),qos_profile_sensor_data)
deadline=time.monotonic()+float(sys.argv[1])
while time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
result={}
for k,v in samples.items():
    if len(v)<2:result[k]={'n':len(v)};continue
    a=np.array(v);xyz=a[:,1:]-a[0,1:];t=a[:,0];gap=np.diff(t)
    result[k]={'n':len(t),'span_s':t[-1]-t[0],'finite':bool(np.isfinite(xyz).all()),'max_xyz':np.abs(xyz).max(axis=0).tolist(),'end_xyz':xyz[-1].tolist(),'max_step_m':np.linalg.norm(np.diff(xyz,axis=0),axis=1).max(),'reversed_or_repeated':int((gap<=0).sum())}
np.savez_compressed('samples.npz',**{k:np.array(v) for k,v in samples.items()})
Path('both-topics.json').write_text(json.dumps(result,indent=2)+'\n');print(result);node.destroy_node();rclpy.shutdown()

