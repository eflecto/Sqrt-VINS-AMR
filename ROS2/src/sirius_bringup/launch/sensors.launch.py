from ament_index_python.packages import get_package_share_path
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    camera_launch = get_package_share_path('realsense2_camera') / 'launch' / 'rs_launch.py'
    camera = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(str(camera_launch)),
        launch_arguments={
            'enable_depth': 'true',
            'enable_color': 'true',
            'enable_gyro': 'true',
            'enable_accel': 'true',
            'unite_imu_method': '2',
            'align_depth.enable': 'true',
            'depth_module.depth_profile': '640x480x15',
            'rgb_camera.color_profile': '640x480x15',
        }.items(),
    )
    return LaunchDescription([
        camera,
        Node(package='sirius_sensors', executable='gnss_node', output='screen'),
        Node(package='sirius_sensors', executable='qmc5883l_node', output='screen'),
        Node(package='sirius_rc', executable='crsf_reader_node', output='screen'),
    ])
