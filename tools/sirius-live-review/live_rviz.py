"""Read-only ROS visualization sidecar for the live, certified Gazebo long-profile launch."""
import json
import math
import sys

import rclpy
from geometry_msgs.msg import Point, PoseWithCovarianceStamped, Quaternion, TransformStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import JointState
from std_msgs.msg import ColorRGBA, String
from tf2_ros import TransformBroadcaster
from visualization_msgs.msg import Marker, MarkerArray
from sirius_gazebo_experiment.logic import relative_to_start
from sirius_gazebo_experiment.long_demo import route_rows


def make_pose(msg):
    p=msg.pose.pose.position
    q=msg.pose.pose.orientation
    return (p.x,p.y,p.z),math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))


def qmultiply(a,b):
    x,y,z,w=a
    u,v,s,t=b
    return Quaternion(x=w*u+x*t+y*s-z*v,y=w*v-x*s+y*t+z*u,
                      z=w*s+x*v-y*u+z*t,w=w*t-x*u-y*v-z*s)


class Viewer(Node):
    def __init__(self):
        super().__init__("live_sirius_review")
        self.anchor=self.gt_anchor=self.pose=None
        self.vio=[]
        self.truth=[]
        self.follow=None
        self.wheels={}
        self.status="waiting"
        self.lr=(0.,0.)
        self.received=0
        self.graph_reported=False
        self.rgb_marker = self.create_publisher(MarkerArray,"/sirius_live_review/markers",10)
        self.tf=TransformBroadcaster(self)
        self.create_subscription(PoseWithCovarianceStamped,"/ov_srvins/poseimu",self.first,qos_profile_sensor_data)
        self.create_subscription(Odometry,"/ov_srvins/odomimu",self.odom,qos_profile_sensor_data)
        self.create_subscription(Odometry,"/sirius_gz/diagnostic/ground_truth",self.gt,qos_profile_sensor_data)
        self.create_subscription(JointState,"/sirius_gz/diagnostic/joints",self.joints,qos_profile_sensor_data)
        self.create_subscription(String,"/sirius_gz/control/status",self.status_cb,10)
        self.create_subscription(JointState,"/sirius_gz/control/wheels",self.command,10)
        self.plan=[(x,y,.030) for x,y,*_ in route_rows()]
        self.obstacles=[(.65+.57*i,sign*(1.8+(i%5)*.11)-.08,.26+.09*((i*13)%10),
                         .14+.03*(i%4),.08*(i%4)) for i in range(21) for sign in (-1,1)]
        self.create_timer(.084,self.tick)

    def first(self,m):
        if self.anchor is None and m.header.frame_id=="global":
            self.anchor=make_pose(m)
            self.get_logger().info("Live VIO visual anchor received from /ov_srvins/poseimu")

    def odom(self,m):
        if self.anchor is None or m.header.frame_id!="global" or m.child_frame_id!="imu":
            return
        self.pose=relative_to_start(*make_pose(m),*self.anchor)
        self.received+=1

    def gt(self,m):
        if self.gt_anchor is None:
            self.gt_anchor=make_pose(m)
        p=relative_to_start(*make_pose(m),*self.gt_anchor)
        self.extend(self.truth,p)

    def joints(self,m):
        self.wheels.update(zip(m.name,m.position))

    def status_cb(self,m):
        self.status=m.data

    def command(self,m):
        if m.name==["left","right"] and len(m.velocity)==2:
            self.lr=tuple(m.velocity)

    @staticmethod
    def extend(history,p):
        if not history or math.dist(history[-1][:2],p[:2])>.040:
            history.append(p)

    @staticmethod
    def marker(i,k,t,color,sz,xyz=(0.,0.,0.)):
        m=Marker()
        m.header.frame_id,m.header.stamp="route",t
        m.ns,m.id="sirius_live",i
        m.type,m.action=k,Marker.ADD
        m.pose.orientation.w=1.
        m.pose.position=Point(x=xyz[0],y=xyz[1],z=xyz[2])
        m.color=ColorRGBA(r=color[0],g=color[1],b=color[2],a=color[3])
        m.scale.x,m.scale.y,m.scale.z=sz
        return m

    def trail(self,i,xyz,t,color,width):
        m=self.marker(i,Marker.LINE_STRIP,t,color,(width,0.,0.))
        m.points=[Point(x=x,y=y,z=z) for x,y,z in xyz]
        return m

    @staticmethod
    def yaw(angle):
        return Quaternion(z=math.sin(angle/2),w=math.cos(angle/2))

    def text(self,i,content,t,xyz,size,color):
        m=self.marker(i,Marker.TEXT_VIEW_FACING,t,color,(0.,0.,size),xyz)
        m.text=content
        return m

    def robot(self,x,y,angle,t):
        c,s=math.cos(angle),math.sin(angle)
        yaw=(0.,0.,math.sin(angle/2),math.cos(angle/2))
        def local(x0,y0,z0):
            return (x+x0*c-y0*s,y+x0*s+y0*c,z0)
        def m(i,kind,xyz,sizes,color,q=None):
            w=self.marker(i,kind,t,color,sizes,local(*xyz))
            w.pose.orientation=q if q is not None else self.yaw(angle)
            return w
        r=[
            m(100,Marker.CUBE,(0.,0.,.145),(.55,.37,.11),(.10,.49,.50,1.)),
            m(101,Marker.CUBE,(-.10,0.,.231),(.26,.23,.08),(.17,.29,.43,1.)),
            m(102,Marker.CUBE,(.195,0.,.27),(.043,.19,.044),(.66,.80,.87,1.)),
            m(103,Marker.ARROW,(.10,0.,.31),(.26,.047,.052),(.38,.95,.81,1.))]
        for side in (1,-1):
            for ax,x0 in enumerate((.225,0.,-.225)):
                key=("left" if side==1 else "right")+"_"+("front","middle","rear")[ax]
                spin=self.wheels.get(key,0.)
                camber=qmultiply(yaw,(math.sqrt(.5),0.,0.,math.sqrt(.5)))
                wheel_yaw=qmultiply(yaw,(0.,math.sin(spin/2),0.,math.cos(spin/2)))
                id=110+6*(side==-1)+ax
                r.append(m(id,Marker.CYLINDER,(x0,side*.25,.08),(.16,.16,.053),(.045,.06,.085,1.),camber))
                r.append(m(id+20,Marker.CYLINDER,(x0,side*.25,.08),(.093,.093,.056),(.27,.80,.75,1.),camber))
                r.append(m(id+40,Marker.CUBE,(x0,side*.279,.08),(.106,.004,.018),(.93,.94,.96,1.),wheel_yaw))
        return r

    def tick(self):
        now=self.get_clock().now()
        if now.nanoseconds == 0: return
        t=now.to_msg()
        if self.pose is None:
            x=y=angle=0.
        else:
            x,y,_,angle=self.pose
            self.extend(self.vio,self.pose)
        if self.follow is None:
            self.follow=(x,y)
        self.follow=tuple(old+.17*(v-old) for old,v in zip(self.follow,(x,y)))
        camera=TransformStamped()
        camera.header.frame_id,camera.header.stamp,camera.child_frame_id="route",t,"sirius_chase"
        camera.transform.translation.x,camera.transform.translation.y=self.follow
        camera.transform.rotation.w=1.
        base=TransformStamped()
        base.header.frame_id,base.header.stamp,base.child_frame_id="route",t,"rover_vio_live"
        base.transform.translation.x,base.transform.translation.y=x,y
        base.transform.translation.z=.08
        base.transform.rotation=self.yaw(angle)
        self.tf.sendTransform([camera,base])
        m=[self.trail(1,self.plan,t,(.43,.64,.99,1.),.040)]
        if len(self.truth)>1:
            m.append(self.trail(2,[(a,b,.074) for a,b,*_ in self.truth],t,(.97,.66,.27,1.),.042))
        if len(self.vio)>1:
            m.append(self.trail(3,[(a,b,.103) for a,b,*_ in self.vio],t,(.33,.91,.76,1.),.039))
        for i,(a,b,h,w,angle0) in enumerate(self.obstacles):
            obstacle=self.marker(300+i,Marker.CUBE,t,(.26,.34,.44,.29),(w,.20,h),(a,b,h/2))
            obstacle.pose.orientation=self.yaw(angle0)
            m.append(obstacle)
        goal=self.marker(4,Marker.SPHERE,t,(1.,.81,.24,1.),(.18,.18,.18),(9.,0.,.13))
        m.append(goal)
        m+=self.robot(x,y,angle,t)
        # This label is a real 3D text marker in RViz; pose and time come from ROS.
        m.append(self.text(5,"LIVE/SIRIUS",t,(x,y,1.05),.133,(.84,.95,.99,1.)))
        m.append(self.text(6,f"{now.nanoseconds/1e9:05.2f}s/{self.status}/{(.04*sum(self.lr)):.2f}m/s",t,(x,y,.82),.102,(.74,.92,.85,1.)))
        m.append(self.text(7,"PLAN/VIO/TRUTH",t,(x,y,1.27),.085,(.89,.94,.99,1.)))
        self.rgb_marker.publish(MarkerArray(markers=m))
        if not self.graph_reported and self.received>=80:
            cn=[v.node_name for v in self.get_publishers_info_by_topic("/clock")]
            on=[v.node_name for v in self.get_publishers_info_by_topic("/ov_srvins/odomimu")]
            rn=[v.node_name for v in self.get_publishers_info_by_topic("/sirius_gz/sensors/rgb/image")]
            receivers=[v.node_name for v in self.get_subscriptions_info_by_topic("/sirius_gz/sensors/rgb/image")]
            if any("bridge" in n for n in cn) and "run_subscribe_msckf" in on and any("rviz" in n for n in receivers) and rn:
                self.graph_reported=True
                self.get_logger().info("LIVE_GRAPH "+json.dumps(dict(clock_publishers=cn,estimator_publishers=on,
                   rgb_publishers=rn,rgb_receivers=receivers,clock_s=now.nanoseconds/1e9)))
        if self.status=="goal" and self.received:
            self.get_logger().info(f"Live sidecar saw goal and {self.received} estimator odometry messages",once=True)


def main():
    rclpy.init()
    n=Viewer()
    try:
        rclpy.spin(n)
    except (KeyboardInterrupt,rclpy.executors.ExternalShutdownException):
        pass
    finally:
        n.destroy_node()
        if rclpy.ok(): rclpy.shutdown()


if __name__=="__main__": main()
