"""Single entry point. No mode opens a motor port."""
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
import math
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument as Arg, ExecuteProcess, IncludeLaunchDescription, OpaqueFunction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


PKG = "sirius_control_experiment"
NS = "sirius_exp"


def build(context):
    arg = lambda name: LaunchConfiguration(name).perform(context)
    mode = arg("mode")
    if mode not in ("sim","external","camera_vio"):
        raise ValueError("mode must be sim, external or camera_vio")
    flag = lambda name: {"true": True, "false": False}[arg(name).lower()]
    simtime = flag("use_sim_time")
    def node(exe, name=None, params=None, remaps=None):
        return Node(package=PKG, executable=exe, name=name or exe, namespace=NS,
                    output="screen", parameters=[{"use_sim_time": simtime, **(params or {})}],
                    remappings=remaps or [])
    actions = []
    route = arg("route_csv")
    frame = "odom" if mode == "sim" else arg("world_frame")
    if mode == "sim":
        route = route or str(Path(get_package_share_directory(PKG))/"routes"/"straight.csv")
        actions.append(node("sim_pose"))
    else:
        raw = arg("imu_to_base").split(",")
        if not route or len(raw) != 7:
            raise ValueError("external pose requires route_csv in estimator world frame and explicit T_imu_base")
        transform = list(map(float, raw))
        if not all(map(math.isfinite, transform)) or not .99 <= math.sqrt(sum(x*x for x in transform[3:])) <= 1.01:
            raise ValueError("invalid imu_to_base: x,y,z,qx,qy,qz,qw")
        actions.append(node("pose_adapter",params={"imu_to_base":transform,"world_frame":frame,
                                                   "odom_child":arg("odom_child")},
                            remaps=[("vio_odom",arg("vio_topic"))]))
    if not Path(route).is_file():
        raise ValueError("missing route CSV: " + route)
    if mode == "camera_vio":
        calib = Path(arg("config_path"))
        if not calib.is_file() or simtime:
            raise ValueError("camera_vio needs a device-matched config_path and live clock")
        def include(pkg, filename, args):
            return IncludeLaunchDescription(PythonLaunchDescriptionSource(
                str(Path(get_package_share_directory(pkg))/"launch"/filename)),launch_arguments=args.items())
        actions += [include("realsense2_camera","rs_launch.py",{
            "camera_namespace":"camera","camera_name":"camera","enable_infra1":"true",
            "enable_infra2":"true","enable_gyro":"true","enable_accel":"true","unite_imu_method":"2",
            "enable_depth":"false","enable_color":"false","depth_module.infra_profile":"640x480x30"}),
            include("ov_srvins","subscribe.launch.py",{"config_path":str(calib.absolute()),
                "namespace":"ov_srvins","use_stereo":"true","max_cameras":"2","rviz_enable":"false"})]
    actions += [node("observer"),node("controller",params={"route_csv":route,"world_frame":frame})]
    rpm = float(arg("full_scale_rpm"))
    if not math.isfinite(rpm) or rpm < 0:
        raise ValueError("full_scale_rpm must be nonnegative")
    actions += [node("uart_preview","preview_"+ch,{"channel":ch,"full_scale_rpm":rpm}) for ch in ("uart0","uart2","uart3")]
    if flag("record"):
        parent = Path(arg("log_root")).expanduser()
        parent.mkdir(parents=True,exist_ok=True)
        path = parent/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:8])
        topics = ["/"+NS+"/"+t for t in ("pose","command","slip_stub","status",
                                            "uart0/preview","uart2/preview","uart3/preview")]
        if rpm > 0:
            topics += ["/"+NS+"/"+ch+"/wire_preview" for ch in ("uart0","uart2","uart3")]
        if mode != "sim":
            topics += [arg("vio_topic")]
        if mode == "camera_vio":
            topics += ["/camera/camera/"+s for s in ("infra1/image_rect_raw","infra2/image_rect_raw",
                "infra1/camera_info","infra2/camera_info","imu")]
        actions.append(ExecuteProcess(cmd=["ros2","bag","record","-s","sqlite3","-o",str(path),
                                           *(["--use-sim-time"] if simtime else []),"--topics",*topics],
                                      output="screen"))
    return actions


def generate_launch_description():
    return LaunchDescription([Arg("mode",default_value="sim"),Arg("route_csv",default_value=""),
        Arg("record",default_value="true"),Arg("log_root",default_value="~/.ros/sirius-experiments"),
        Arg("vio_topic",default_value="/ov_srvins/odomimu"),Arg("world_frame",default_value="global"),
        Arg("odom_child",default_value="imu"),Arg("imu_to_base",default_value=""),
        Arg("full_scale_rpm",default_value="0"),Arg("config_path",default_value=""),Arg("use_sim_time",default_value="false"),OpaqueFunction(function=build)])
