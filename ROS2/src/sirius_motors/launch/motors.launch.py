from ament_index_python.packages import get_package_share_path
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    config = str(get_package_share_path('sirius_motors') / 'config' / 'motors.yaml')
    return LaunchDescription([
        DeclareLaunchArgument('config', default_value=config),
        DeclareLaunchArgument('dry_run', default_value='true'),
        Node(package='sirius_motors', executable='motor_uart_node', output='screen',
             parameters=[LaunchConfiguration('config'), {
                 'dry_run': ParameterValue(LaunchConfiguration('dry_run'), value_type=bool),
             }]),
    ])
