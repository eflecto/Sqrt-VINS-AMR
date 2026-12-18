"""Sirius on Gazebo Harmonic. Production UART and robot bringup are not used."""
from datetime import datetime, timezone
from pathlib import Path
import math
from uuid import uuid4
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument as Arg, ExecuteProcess, OpaqueFunction, SetEnvironmentVariable, LogInfo
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from sirius_gazebo_experiment.logic import control_settings, observer_settings
from sirius_gazebo_experiment.long_demo import write_course, write_world
from sirius_gazebo_experiment.loop_route import write_world as write_loop_world
from sirius_gazebo_experiment.corridor_network import write_world as write_corridor_world
from sirius_gazebo_experiment.contact_profile import install as install_contacts, CONTACT_GZ, FLOOR_GZ

PKG="sirius_gazebo_experiment"
NS="sirius_gz"


def bridge_args(contact_only=False,fixture=False):
    # Only this last, explicitly ROS -> GZ, topic can affect a simulator.
    g="/sirius"
    s="/"+NS
    out=[("/clock","/world/sirius_lab/clock","rosgraph_msgs/msg/Clock","gz.msgs.Clock","["),
         (s+"/diagnostic/ground_truth",g+"/ground_truth","nav_msgs/msg/Odometry","gz.msgs.Odometry","["),
         (s+"/diagnostic/joints",g+"/joints","sensor_msgs/msg/JointState","gz.msgs.Model","["),
         (s+"/sensors/imu",g+"/imu","sensor_msgs/msg/Imu","gz.msgs.IMU","["),
         (s+"/drive/cmd_vel",g+"/drive","geometry_msgs/msg/Twist","gz.msgs.Twist","]")]
    if contact_only:
        out.append((s+"/diagnostic/wall_contacts",CONTACT_GZ,"ros_gz_interfaces/msg/Contacts","gz.msgs.Contacts","["))
    if fixture:
        out.append((s+"/diagnostic/floor_contacts_probe",FLOOR_GZ,"ros_gz_interfaces/msg/Contacts","gz.msgs.Contacts","["))
    for cam in ("nav_left","nav_right","rgb"):
        for key,rtype,gtype in (("image","Image","Image"),("camera_info","CameraInfo","CameraInfo")):
            out.append((s+"/sensors/"+cam+"/"+key,g+"/"+cam+"/"+key,"sensor_msgs/msg/"+rtype,"gz.msgs."+gtype,"["))
    return [f"{gz}@{ros_type}{side}{gz_type}" for _,gz,ros_type,gz_type,side in out],[
        (gz,ros) for ros,gz,*_ in out]


def build(context):
    a=lambda key:LaunchConfiguration(key).perform(context)
    yes=lambda key:{"true":True,"false":False}[a(key).lower()]
    mode=a("pose_source")
    if mode not in ("sqrtvins","truth_smoke"):
        raise ValueError("choose sqrtvins or explicit truth_smoke")
    vio=mode=="sqrtvins"
    cut=float(a("fault_drop_right_after_s"))
    if not math.isfinite(cut) or cut<0 or (cut>0 and (not vio or cut<7)):
        raise ValueError("fault injection is VIO-only and requires >=7 simulation seconds")
    share=Path(get_package_share_directory(PKG))
    config=share/"config"
    profile=a("profile")
    survey_scene=yes("survey_scene")
    survey_aid=yes("survey_aid")
    contact_only=profile in ("corridor_contact_probe","corridor_contact_endurance","corridor_contact_fixture")
    fixture=profile=="corridor_contact_fixture"
    if not contact_only and profile not in ("short","long","medium","endurance","corridor_probe","corridor_endurance"):
        raise ValueError("invalid Gazebo experiment profile")
    long=profile=="long"
    stadium=profile in ("medium","endurance")
    corridor=contact_only or profile in ("corridor_probe","corridor_endurance")
    closed=stadium or corridor
    full=profile in ("endurance","corridor_endurance","corridor_contact_endurance")
    if (survey_scene and (not corridor or not vio)) or (survey_aid and not survey_scene):
        raise ValueError("Survey aids are opt-in Gazebo corridor profiles and require surveyed camera markers")
    if (long or closed) and not vio:
        raise ValueError("long demo must use real Gazebo stereo/IMU-driven sqrtvins")
    path=a("path_csv") or ("" if long or closed else str(config/"path.csv"))
    control=a("control_csv") or str(config/("MediumControlParams.csv" if closed else "LongControlParams.csv" if long else "ControlParams.csv"))
    observer=a("observer_csv") or str(config/"ObserverParams.csv")
    if path and not Path(path).is_file():
        raise ValueError("path_csv does not exist")
    if vio:
        get_package_share_directory("ov_srvins")  # abort, no silent truth fallback
    p=control_settings(control)
    observer_settings(observer)
    if (p.radius,p.track)!=(.08,.50):
        raise ValueError("ControlParams radius/track must match this SDF (.08/.50 m)")
    root=Path(a("output")).expanduser().absolute() if a("output") else Path.home()/".ros"/(
        "sirius-gz-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")+"-"+uuid4().hex[:8])
    root.mkdir(parents=True,exist_ok=False)
    (root/"pose_source.txt").write_text(mode+"\n",encoding="utf-8")
    (root/"profile.txt").write_text(profile+"\n",encoding="utf-8")
    world=share/"worlds"/"sirius_lab.sdf"
    if long:
        if not path:
            path=str(root/"path.csv")
            write_course(Path(path))
        generated=root/"sirius_long_lab.sdf"
        write_world(world,generated)
        world=generated
    if stadium:
        generated=root/"sirius_stadium_lab.sdf"
        write_loop_world(world,generated)
        world=generated
        (root/"stadium.txt").write_text("radius_m=2.5, straight_m=12, straight_speed_m_s=.78, turn_speed_m_s=.62, wheel_limit_rad_s=12\n")
    if corridor:
        generated=root/"sirius_corridor_network.sdf"
        write_corridor_world(world,generated)
        if survey_scene:
            from sirius_gazebo_experiment.survey import install_survey
            install_survey(generated)
        if contact_only:install_contacts(generated,fixture)
        world=generated
    base={"use_sim_time":True}
    selected=("/sirius_gz/nav/surveyed" if survey_aid else "/ov_srvins/odomimu") if vio else f"/{NS}/diagnostic/ground_truth"
    local_remaps=[("nav/selected",selected),("nav/vio_correction","/ov_srvins/poseimu")]
    params={"observer_csv":observer,"control_csv":control}
    def node(exe,p=None,remaps=None):
        return Node(package=PKG,executable=exe,namespace=NS,output="screen",
                    parameters=[base,p or {}],remappings=remaps or [])
    args,maps=bridge_args(contact_only,fixture)
    seed=a("sim_seed")
    if seed and (not seed.isdecimal() or not 0<=int(seed)<2**31):
        raise ValueError("invalid Gazebo seed")
    gz=["gz","sim","-r"]+(["--seed",seed] if seed else [])+(["-s","--headless-rendering"] if not yes("gui") else [])
    actions=[
        SetEnvironmentVariable("ROS_AUTOMATIC_DISCOVERY_RANGE","LOCALHOST"),
        SetEnvironmentVariable("GZ_PARTITION","sirius_"+uuid4().hex),
        SetEnvironmentVariable("GZ_IP","127.0.0.1"),
        LogInfo(msg=f"POSE SOURCE: {mode}; log directory: {root}. No physical ports."),
        ExecuteProcess(cmd=gz+[str(world)],output="screen"),
        Node(package="ros_gz_bridge",executable="parameter_bridge",arguments=args,remappings=maps,
             parameters=[base],output="screen"),
        node("filter_imu",{"observer_csv":observer}),
        node("observer",params,local_remaps),
        node("controller",{**params,"path_csv":path,"vio":vio,"stadium":stadium,"corridor_network":corridor,"contact_stop_only":contact_only,"contact_floor_fixture":fixture,"wheel_slew_rad_s2":24. if long or closed else 0.},local_remaps),
        node("gazebo_drive",params),
        node("record_run",{"output":str(root),"vio":vio,"video":yes("rgb_video"),"track_video":(long or closed) and yes("track_video"),
                           "video_sample_period_s":4.8 if full else .16 if closed else 0.,
                           "csv_sample_period_s":.19 if full else .04 if closed else 0.},local_remaps),
    ]
    if vio:
        calib=Path(a("vio_config")).expanduser() if a("vio_config") else config/"vio"/"estimator_config.yaml"
        if not calib.is_file(): raise ValueError("vio_config does not exist")
        remaps=[]
        if cut:
            actions += [node("stereo_fault_gate",{"until_s":cut})]
            remaps=[(f"/{NS}/sensors/nav_right/image",f"/{NS}/fault/nav_right/image")]
        actions += [Node(package="ov_srvins",executable="run_subscribe_msckf",namespace="ov_srvins",
            parameters=[base,{"verbosity":"INFO","config_path":str(calib.absolute()),"use_stereo":True,
                              "max_cameras":2,"save_total_state":False,"sirius_review_track_period_sec":.19 if closed else 0.}],remappings=remaps,output="screen")]
    if survey_aid:
        actions.append(node("survey_aid",{"output":str(root)}))
    if yes("audit_bag"):
        if not (corridor and vio):
            raise ValueError("Raw stereo audit recording is limited to the Gazebo corridor VIO profiles")
        raw=["/clock",f"/{NS}/sensors/imu",f"/{NS}/nav/imu_filtered"]
        for camera in ("nav_left","nav_right"):
            raw += [f"/{NS}/sensors/{camera}/image",f"/{NS}/sensors/{camera}/camera_info"]
        actions.append(ExecuteProcess(cmd=["ros2","bag","record","--use-sim-time",
            "-s","mcap","--storage-preset-profile","zstd_fast","-o",str(root/"raw_stereo_imu"),
            "--topics",*raw],output="screen",name="Raw_stereo_IMU_record"))
    if yes("record_bag"):
        topics=[r for _,r in maps if "camera_info" in r or "/sensors" in r or r=="/clock"]
        topics.extend(["/"+NS+"/"+q for q in ["nav/imu_filtered","diagnostic/ground_truth","control/wheels",
            "control/status","control/slip_stub","drive/cmd_vel"]])
        topics += ["/"+NS+f"/motors/controller_{i}/uart{u}_preview" for i,u in enumerate((0,2,3),start=1)]
        if vio: topics += ["/ov_srvins/odomimu","/ov_srvins/poseimu"]
        actions.append(ExecuteProcess(cmd=["ros2","bag","record","--use-sim-time","-s","sqlite3","-o",
                                           str(root/"bag"),"--topics",*topics],output="screen"))
    return actions


def generate_launch_description():
    defaults={"pose_source":"sqrtvins","profile":"short","gui":"false","rgb_video":"true","track_video":"true","record_bag":"false","audit_bag":"false","sim_seed":"","survey_scene":"false","survey_aid":"false",
              "fault_drop_right_after_s":"0","output":"","path_csv":"","control_csv":"","observer_csv":"","vio_config":""}
    return LaunchDescription([*[Arg(k,default_value=v) for k,v in defaults.items()],OpaqueFunction(function=build)])
