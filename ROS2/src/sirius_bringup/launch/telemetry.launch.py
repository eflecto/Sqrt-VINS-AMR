"""Minimal GNSS and CRSF runtime for the ground station, without camera load."""

from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package='sirius_sensors', executable='gnss_node', output='screen'),
        Node(package='sirius_rc', executable='crsf_reader_node', output='screen'),
    ])
