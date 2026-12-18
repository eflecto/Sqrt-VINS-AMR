"""Capture a real Gazebo RGB frame via ROS, no controls and no estimator."""
import rclpy,time
from PIL import Image
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image as Msg

def main():
    rclpy.init()
    node=rclpy.create_node("read_only_corridor_render_witness")
    done=False
    deadline=time.monotonic()+40
    def update(msg):
        nonlocal done
        if done or msg.header.stamp.sec<2:return
        mode={"rgb8":"RGB","bgr8":"BGR","rgba8":"RGBA","bgra8":"BGRA"}.get(msg.encoding)
        if not mode:raise ValueError(msg.encoding)
        raw_mode="RGBA" if len(mode)==4 else "RGB"
        pic=Image.frombytes(raw_mode,(msg.width,msg.height),bytes(msg.data),"raw",mode,msg.step).convert("RGB")
        pic.save("/tmp/sirius-texture-preview-real-gazebo.png")
        print("Real Gazebo RGB stamp:",msg.header.stamp.sec,msg.header.stamp.nanosec,
              "dimensions:",pic.size,"distinct colors:",len(pic.getcolors(pic.width*pic.height)),flush=True)
        done=True
    sub=node.create_subscription(Msg,"/sirius/rgb/image",update,qos_profile_sensor_data)
    try:
        while not done and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    return not done

if __name__=="__main__":raise SystemExit(main())
