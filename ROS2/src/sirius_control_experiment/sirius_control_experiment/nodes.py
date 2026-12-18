"""ROS 2 transport. This package never imports a serial driver."""
import math
import time
from dataclasses import dataclass
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from geometry_msgs.msg import PoseStamped, Vector3Stamped
from nav_msgs.msg import Odometry
from sensor_msgs.msg import JointState
from std_msgs.msg import String, UInt8MultiArray
from .model import Command, Route, compose_base, firmware_channels, normalized, propagate, recent

NAMES = ["right", "left"]
MAX_AGE = .25


@dataclass
class Sample:
    value: object
    stamp: float
    arrival: float


def unpack_stamp(h):
    return h.stamp.sec + h.stamp.nanosec*1e-9


class Experiment(Node):
    def cache(self, value, header):
        return Sample(value, unpack_stamp(header), time.monotonic())

    def fresh(self, sample):
        return (sample is not None and recent(time.monotonic(), sample.arrival, MAX_AGE)
                and recent(self.get_clock().now().nanoseconds*1e-9, sample.stamp, MAX_AGE))

    def state(self, cmd):
        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = NAMES
        msg.velocity = [cmd.right, cmd.left]
        return msg

    def wheel_sample(self, msg):
        if (list(msg.name) != NAMES or len(msg.velocity) != 2 or
                not all(math.isfinite(v) and abs(v) <= 37.500001 for v in msg.velocity)):
            return None
        return self.cache(Command(*msg.velocity,"tracking"), msg.header)


class Simulator(Experiment):
    def __init__(self):
        super().__init__("sim_pose")
        self.pub = self.create_publisher(PoseStamped, "pose", 10)
        self.sub = self.create_subscription(JointState,"command",self.receive,10)
        self.pose, self.u = (0., .08, 0.), None
        self.last = self.get_clock().now().nanoseconds
        self.timer = self.create_timer(.033,self.tick)

    def receive(self,m):
        self.u = self.wheel_sample(m)

    def tick(self):
        now = self.get_clock().now()
        dt = (now.nanoseconds-self.last)*1e-9
        self.last = now.nanoseconds
        if 0 < dt <= .2 and self.fresh(self.u):
            self.pose = propagate(self.pose,self.u.value,dt)
        x,y,yaw = self.pose
        m = PoseStamped()
        m.header.frame_id, m.header.stamp = "odom", now.to_msg()
        m.pose.position.x, m.pose.position.y = x,y
        m.pose.orientation.z,m.pose.orientation.w = math.sin(yaw/2),math.cos(yaw/2)
        self.pub.publish(m)


class Adapter(Experiment):
    def __init__(self):
        super().__init__("pose_adapter")
        vals = list(self.declare_parameter("imu_to_base", [0.,0.,0.,0.,0.,0.,1.]).value)
        self.child = self.declare_parameter("odom_child","imu").value
        self.world = self.declare_parameter("world_frame","global").value
        if len(vals) != 7:
            raise ValueError("T_imu_base requires x,y,z,qx,qy,qz,qw")
        self.xyz, self.q = vals[:3], normalized(vals[3:])
        if not all(map(math.isfinite,self.xyz)):
            raise ValueError("invalid extrinsic translation")
        self.pub = self.create_publisher(PoseStamped,"pose",10)
        self.sub = self.create_subscription(Odometry,"vio_odom",self.receive,qos_profile_sensor_data)

    def receive(self,m):
        if m.child_frame_id != self.child or m.header.frame_id != self.world:
            return  # controller sees no new pose and times out
        po = m.pose.pose
        a,b = po.position,po.orientation
        try:
            xyz,q = compose_base((a.x,a.y,a.z),(b.x,b.y,b.z,b.w),self.xyz,self.q)
        except ValueError:
            return
        p = PoseStamped()
        p.header=m.header
        p.pose.position.x,p.pose.position.y,p.pose.position.z=xyz
        p.pose.orientation.x,p.pose.orientation.y,p.pose.orientation.z,p.pose.orientation.w=q
        self.pub.publish(p)


class Observer(Experiment):
    def __init__(self):
        super().__init__("observer")
        self.pose = self.u = None
        self.p = self.create_subscription(PoseStamped,"pose",self.receive_pose,10)
        self.c = self.create_subscription(JointState,"command",self.receive_cmd,10)
        self.pub = self.create_publisher(Vector3Stamped,"slip_stub",10)
        self.timer = self.create_timer(.033,self.tick)

    def receive_pose(self,m):
        self.pose = self.cache(m,m.header)

    def receive_cmd(self,m):
        self.u = self.wheel_sample(m)

    def tick(self):
        if self.fresh(self.pose) and self.fresh(self.u):
            m = Vector3Stamped()  # alpha [rad], lambda_R, lambda_L; all zero
            m.header = self.pose.value.header
            self.pub.publish(m)


class Controller(Experiment):
    def __init__(self):
        super().__init__("controller")
        self.route = Route.from_csv(self.declare_parameter("route_csv","").value)
        self.frame = self.declare_parameter("world_frame","odom").value
        self.pose = self.slip = None
        self.p = self.create_subscription(PoseStamped,"pose",self.receive_pose,10)
        self.s = self.create_subscription(Vector3Stamped,"slip_stub",self.receive_slip,10)
        self.pub = self.create_publisher(JointState,"command",10)
        self.note = self.create_publisher(String,"status",10)
        self.timer = self.create_timer(.033,self.tick)

    def receive_pose(self,m):
        q = m.pose.orientation
        try:
            x,y,z,w = normalized((q.x,q.y,q.z,q.w))
            yaw = math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
            xyz = m.pose.position
            if m.header.frame_id != self.frame or not all(map(math.isfinite,(xyz.x,xyz.y,xyz.z))):
                raise ValueError("invalid frame/position")
            self.pose = self.cache((xyz.x,xyz.y,yaw),m.header)
        except ValueError:
            self.pose = None

    def receive_slip(self,m):
        self.slip = (self.cache((m.vector.x,m.vector.y,m.vector.z),m.header)
                     if m.header.frame_id == self.frame else None)

    def tick(self):
        cmd = Command(status="no_fresh_pose_or_slip")
        if self.fresh(self.pose) and self.fresh(self.slip):
            cmd = self.route.command(self.pose.value,self.slip.value)
        self.pub.publish(self.state(cmd))
        self.note.publish(String(data=cmd.status))


class Preview(Experiment):
    """Receives the same L/R wheels independently for each board. No I/O."""
    def __init__(self):
        super().__init__("uart_preview")
        self.u = None
        channel = self.declare_parameter("channel","uart0").value
        if channel not in ("uart0","uart2","uart3"):
            raise ValueError("unknown channel")
        self.sub = self.create_subscription(JointState,"command",self.receive,10)
        self.pub = self.create_publisher(JointState,channel+"/preview",10)
        self.rpm = float(self.declare_parameter("full_scale_rpm",0.).value)
        if not math.isfinite(self.rpm) or self.rpm < 0:
            raise ValueError("full_scale_rpm must be nonnegative")
        self.wire = None
        if self.rpm > 0:
            from sirius_motors.protocol import encode_command
            self.encode = encode_command
            self.wire = self.create_publisher(UInt8MultiArray,channel+"/wire_preview",10)
        self.timer = self.create_timer(.025,self.tick)

    def receive(self,m):
        self.u = self.wheel_sample(m)

    def tick(self):
        cmd = self.u.value if self.fresh(self.u) else Command()
        self.pub.publish(self.state(cmd))
        if self.wire is not None:
            left,right = firmware_channels(cmd,self.rpm)
            self.wire.publish(UInt8MultiArray(data=list(self.encode(left,right))))


def spin(cls):
    rclpy.init()
    node = None
    try:
        node = cls()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


def sim_pose(): spin(Simulator)
def pose_adapter(): spin(Adapter)
def observer(): spin(Observer)
def controller(): spin(Controller)
def uart_preview(): spin(Preview)
