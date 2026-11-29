#!/usr/bin/env bash
set -e
source /opt/ros/jazzy/setup.bash
source ~/sirius_ws/install/setup.bash
set -uo pipefail
exec ros2 launch sirius_bringup telemetry.launch.py
