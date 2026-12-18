"""Sirius wall-time bench by default; camera and any UART write are explicit."""
from datetime import datetime,timezone
import math
from pathlib import Path
import re
from uuid import uuid4
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument as Arg,IncludeLaunchDescription,OpaqueFunction,ExecuteProcess,SetEnvironmentVariable
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

PKG='sirius_pi_deploy'
def _include(pkg,filename,args):
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(str(
        Path(get_package_share_directory(pkg))/'launch'/filename)),launch_arguments=args.items())

def build(context):
    val=lambda k:LaunchConfiguration(k).perform(context)
    def flag(k):
        return {'true':True,'false':False}[val(k).lower()]
    camera=flag('camera')
    mode=val('mode')
    if mode not in ('preview','lifted_bench'):
        raise ValueError('mode must be preview or lifted_bench')
    if mode=='lifted_bench' and not camera:
        raise ValueError('lifted bench needs the real camera and VIO')
    base=val('expected_stereo_base_m')
    expected=[float(x) for x in val('expected_intrinsics').split(',')]
    if len(expected)!=4 or not all(map(math.isfinite,expected)):
        raise ValueError('invalid expected intrinsics')
    base=float(base)
    actions=[]
    if camera:
        cp=Path(val('config_path')).expanduser().resolve()
        serial=val('camera_serial')
        if not re.fullmatch(r'[0-9]{10,14}',serial) or not cp.is_file():
            raise ValueError('camera needs explicit serial and existing serial-specific estimator configuration')
        if serial!='947122071240' and (cp.parent.name=='d435i-947122071240'
                 or val('expected_intrinsics')==DEFAULT_K or val('expected_stereo_base_m')==DEFAULT_BASE):
            raise ValueError('another camera requires its own calibration and audit intrinsics/baseline')
        if not all((cp.parent/n).is_file() for n in ('kalibr_imu_chain.yaml','kalibr_imucam_chain.yaml')):
            raise ValueError('keep the camera and IMU chain files alongside the estimator profile')
        actions+=[
            _include('realsense2_camera','rs_launch.py',{
                'camera_namespace':'camera','camera_name':'camera','serial_no':'_'+serial,
                'enable_infra1':'true','enable_infra2':'true','enable_gyro':'true','enable_accel':'true',
                'unite_imu_method':'2','gyro_fps':'200','accel_fps':'63','enable_depth':'false',
                'enable_color':str(flag('rgb')).lower(),'depth_module.infra_profile':'640x480x30',
                'rgb_camera.color_profile':'640x480x30','wait_for_device_timeout':'15.0'}),
            Node(package='ov_srvins',executable='run_subscribe_msckf',namespace='ov_srvins',
                 output='screen',parameters=[{'use_sim_time':False,'use_stereo':True,
                     'max_cameras':2,'config_path':str(cp),'sirius_review_track_period_sec':.20}]),
        ]
    if val('route_preview'):
        if not camera or not val('imu_to_base'):
            raise ValueError('route preview requires live VIO and an explicit measured T_imu_base')
        actions.append(_include('sirius_control_experiment','sirius.launch.py',{
            'mode':'external','record':'false','route_csv':str(Path(val('route_preview')).expanduser()),
            'imu_to_base':val('imu_to_base'),'use_sim_time':'false','vio_topic':'/ov_srvins/odomimu',
            'full_scale_rpm':'0'}))
    actions.append(Node(package=PKG,executable='pilot',output='screen',parameters=[{
        'use_sim_time':False,'mode':mode,'bind':val('bind'),'port':int(val('port')),
        'limit':int(val('limit')),'camera_profile_checked':camera,
        'token_file':val('token_file'),'bench_manifest':val('bench_manifest'),
        'expected_intrinsics':expected,'expected_stereo_base_m':base,
        'events_log':val('events_log')}]))
    if val('record_root'):
        record=Path(val('record_root')).expanduser().resolve()
        record.mkdir(parents=True,exist_ok=True)
        out=record/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid4().hex[:8])
        topics=['/sirius_pi/status','/sirius_pi/command']+['/sirius_pi/'+c+'/preview' for c in ('uart0','uart2','uart3')]
        if camera:
            topics+=['/ov_srvins/poseimu','/ov_srvins/odomimu','/camera/camera/imu','/camera/camera/infra1/camera_info','/camera/camera/infra2/camera_info']
            if flag('record_images'):
                topics+=['/camera/camera/infra1/image_rect_raw','/camera/camera/infra2/image_rect_raw']
                if flag('rgb'): topics+=['/camera/camera/color/image_raw']
        if val('route_preview'):
            topics+=['/sirius_exp/pose','/sirius_exp/command','/sirius_exp/status','/sirius_exp/slip_stub']
        actions.append(ExecuteProcess(cmd=['ros2','bag','record','-s','mcap','-o',str(out),'--topics',*topics],output='screen'))
    return actions

DEFAULT_K='384.845703125,384.845703125,315.533721924,242.486587524'
DEFAULT_BASE='0.05033440515399'
def generate_launch_description():
    return LaunchDescription([
        SetEnvironmentVariable('ROS_AUTOMATIC_DISCOVERY_RANGE','LOCALHOST'),
        Arg('mode',default_value='preview'), Arg('bind',default_value='127.0.0.1'),
        Arg('port',default_value='8765'), Arg('limit',default_value='150'),
        Arg('token_file',default_value='~/.config/sirius/operator.token'),Arg('events_log',default_value=''),
        Arg('camera',default_value='false'), Arg('rgb',default_value='false'),
        Arg('camera_serial',default_value='947122071240'), Arg('config_path',default_value=''),
        Arg('expected_intrinsics',default_value=DEFAULT_K), Arg('expected_stereo_base_m',default_value=DEFAULT_BASE),
        Arg('bench_manifest',default_value=''),Arg('route_preview',default_value=''),Arg('imu_to_base',default_value=''),
        Arg('record_root',default_value=''),Arg('record_images',default_value='false'),
        OpaqueFunction(function=build)])
