#!/bin/bash
set -eo pipefail
source env.sh
exp="$PWD"; arch="$ws/recordings/2026-11-23"; d=$(mktemp -d "$exp/ros-native-XXXX"); cd "$d"
export ROS_DOMAIN_ID=82 ROS_LOCALHOST_ONLY=1
env GAP_GYRO=.1 GAP_ACCEL=1 SAT_ANGLE=.06 LD_PRELOAD="$exp/native-gate.so:$exp/saturation.so" "$ws/build/ov_srvins/run_subscribe_msckf" "$exp/../w2-85/estimator_config.yaml" --ros-args -r __ns:=/sirius_vio < /dev/null >vio.log 2>&1 & vio=$!
python3 "$arch/tools/watch.py" >watch.log 2>&1 & mon=$!
cleanup(){ kill -TERM "$mon" 2>/dev/null || true; wait "$mon" 2>/dev/null || true; kill -INT "$vio" 2>/dev/null || true; wait "$vio" 2>/dev/null || true; }
trap cleanup EXIT
for i in {1..15}; do if [[ -f watch-ready ]] && ros2 node info /sirius_vio/run_subscribe_msckf >subs 2>/dev/null && grep -q 'infra2/image_rect_raw' subs; then break;fi;sleep 0.5;done
test -f watch-ready && grep -q 'infra2/image_rect_raw' subs
ros2 bag play "$arch/results/d435i-20261123-153258-554030/stereo-imu" --rate 1 < /dev/null >play.log 2>&1
sleep 2
kill -0 "$vio"
cleanup; trap - EXIT; sync trajectory.csv; touch FINISHED
