"""Read-only offline replay witness for pose rates and estimated position."""
import argparse
import csv
from pathlib import Path

import rclpy
from geometry_msgs.msg import PoseWithCovarianceStamped
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data


def stamp(m):
    h=m.header.stamp
    return h.sec*1000000000+h.nanosec


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    a=p.parse_args()
    rclpy.init()
    n=rclpy.create_node("read_only_straight_replay_witness")
    streams=[]
    def subscribe(kind,topic,name,pose):
        f=(a.directory/name).open("w",newline="",encoding="utf-8");streams.append(f)
        w=csv.writer(f)
        w.writerow(("stamp_ns","x_m","y_m","z_m","qx","qy","qz","qw"))
        def cb(m):
            v=pose(m)
            w.writerow((stamp(m),v.position.x,v.position.y,v.position.z,
               v.orientation.x,v.orientation.y,v.orientation.z,v.orientation.w))
        n.create_subscription(kind,topic,cb,qos_profile_sensor_data)
    subscribe(PoseWithCovarianceStamped,"/ov_srvins/poseimu","offline_sqrtvins_visual.csv",lambda m:m.pose.pose)
    subscribe(Odometry,"/ov_srvins/odomimu","offline_sqrtvins_prediction.csv",lambda m:m.pose.pose)
    try:rclpy.spin(n)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):pass
    finally:
        for f in streams:f.close()
        n.destroy_node()
        if rclpy.ok():rclpy.shutdown()


if __name__=="__main__":main()
