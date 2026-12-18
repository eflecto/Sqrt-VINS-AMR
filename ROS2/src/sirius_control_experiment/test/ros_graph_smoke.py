"""ROS Jazzy acceptance test against a running default launch in its own DDS domain."""
import math
import time
import rclpy
from geometry_msgs.msg import PoseStamped, Vector3Stamped
from sensor_msgs.msg import JointState
from std_msgs.msg import String


def main():
    rclpy.init()
    n=rclpy.create_node("sirius_acceptance_witness")
    ns="/sirius_exp/"
    previews={k:{"moving":False,"last":None} for k in ("uart0","uart2","uart3")}
    obs={"goal":False,"slip":False,"pose":None,"command":None}
    def command(m,k=None):
        assert list(m.name)==["right","left"]
        pair=tuple(m.velocity)
        assert len(pair)==2 and all(math.isfinite(v) and abs(v)<=37.500001 for v in pair)
        if k is None: obs["command"]=pair
        else:
            previews[k]["moving"] |= any(v!=0 for v in pair)
            previews[k]["last"]=pair
    def slip(m):
        assert (m.vector.x,m.vector.y,m.vector.z)==(0.,0.,0.)
        obs["slip"]=True
    def pose(m):
        assert m.header.frame_id=="odom"
        obs["pose"]=(m.pose.position.x,m.pose.position.y)
    def status(m):
        if m.data=="goal": obs["goal"]=True
    subs=[n.create_subscription(PoseStamped,ns+"pose",pose,10),
          n.create_subscription(JointState,ns+"command",command,10),
          n.create_subscription(String,ns+"status",status,10),
          n.create_subscription(Vector3Stamped,ns+"slip_stub",slip,10)]
    for k in previews:
        subs.append(n.create_subscription(JointState,ns+k+"/preview",lambda m,k=k:command(m,k),10))
    timeout=time.monotonic()+45
    try:
        while time.monotonic()<timeout:
            rclpy.spin_once(n,timeout_sec=.1)
            if (obs["goal"] and obs["slip"] and obs["command"]==(0.,0.) and obs["pose"]
                    and all(v["moving"] and v["last"]==(0.,0.) for v in previews.values())):
                assert math.dist(obs["pose"],(3.,0.))<=.041
                print("PASS: fresh pose, zero-slip observer, three moving previews, goal, all stopped")
                return 0
        raise SystemExit("FAIL: "+str((obs,previews)))
    finally:
        n.destroy_node()
        rclpy.shutdown()


if __name__=="__main__":
    raise SystemExit(main())
