#!/usr/bin/env bash
set -eo pipefail
bag="$1"
out="$2"
mode="${3:-raw}"
mkdir -p "$out"
source /opt/ros/jazzy/setup.bash
source /tmp/sqrtvins_ws/install/setup.bash
source ROS2/install/setup.bash
export ROS_DOMAIN_ID=135 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export LP_NUM_THREADS=2
a=ROS2/src/sirius_gazebo_experiment/
root="$PWD/$a"
cfg="$root/config/vio/estimator_config.yaml"
pids=()
cleanup(){
 for p in "${pids[@]}"; do kill -INT "$p" 2>/dev/null || true; done
 sleep 2
 for p in "${pids[@]}"; do kill -TERM "$p" 2>/dev/null || true; done
 sleep 1
 for p in "${pids[@]}"; do kill -KILL "$p" 2>/dev/null || true; wait "$p" 2>/dev/null || true; done
}
trap cleanup EXIT
ov_exe="$(ros2 pkg prefix ov_srvins)/lib/ov_srvins/run_subscribe_msckf"
"$ov_exe" --ros-args -r __ns:=/ov_srvins -p use_sim_time:=true -p config_path:="$cfg" \
    -p use_stereo:=true -p max_cameras:=2 -p save_total_state:=true \
    -p filepath_est:="$out/state_estimate.txt" -p filepath_std:="$out/state_deviation.txt" \
    -p sirius_review_track_period_sec:=1.0 >"$out/estimator.log" 2>&1 &
pids+=("$!")
python3 "$root/test/capture_replay_pose.py" "$out" >"$out/witness.log" 2>&1 &
pids+=("$!")
if [[ "$mode" == survey ]]; then
 ros2 run sirius_gazebo_experiment survey_aid --ros-args -p use_sim_time:=true -p output:="$out" >"$out/survey_node.log" 2>&1 &
 pids+=("$!")
fi
# Feed only recorded inputs and original /clock; never replay pose,
# ground truth, motor/control outputs, or a generated replacement clock.
sleep 3
timeout --kill-after=10s 530s ros2 bag play "$bag" --rate 0.75 --topics \
 /clock /sirius_gz/nav/imu_filtered /sirius_gz/sensors/nav_left/image /sirius_gz/sensors/nav_right/image \
 /sirius_gz/sensors/nav_left/camera_info /sirius_gz/sensors/nav_right/camera_info >"$out/rosbag-play.log" 2>&1
sleep 2
cleanup
pids=()
test -s "$out/offline_sqrtvins_visual.csv"
test -s "$out/state_estimate.txt"
