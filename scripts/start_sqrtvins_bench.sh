#!/usr/bin/env bash
set -eo pipefail
workspace="$HOME/sqrtvins_ws"
source /opt/ros/jazzy/setup.bash
source "$workspace/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$workspace/deps/root/usr/lib/aarch64-linux-gnu:$workspace/build/ov_srvins:${LD_LIBRARY_PATH:-}"
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-58}"
binary="$workspace/build/ov_srvins/run_subscribe_msckf"
profile="$workspace/profiles/d435i-947122071240/estimator_config.yaml"
test -x "$binary" && test -r "$profile" || { echo "Missing build or profile" >&2; exit 1; }
mode=live
if (( $# )); then
    if [[ $# != 2 || $1 != --bag || ! -r "$2/metadata.yaml" ]]; then
        echo "Usage: $0 [--bag ROS2_BAG_DIRECTORY]" >&2
        exit 2
    fi
    mode=replay
    bag=$2
fi
if ros2 node list | grep -Ex '/camera/camera|/sirius_vio/run_subscribe_msckf'; then
    echo "Camera or VIO node already active in this domain" >&2
    exit 1
fi
logdir=$(mktemp -d "$workspace/$mode-$(date +%Y%m%d-%H%M%S)-XXXX")
echo "Logs: $logdir"
cleanup() {
    for pid in "${vio_pid:-}" "${source_pid:-}"; do
        if [[ -n "$pid" ]]; then
            kill -INT -- "-$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
}
trap cleanup EXIT
trap 'exit 130' INT TERM
if [[ $mode == live ]]; then
    setsid ros2 launch realsense2_camera rs_launch.py enable_infra1:=true enable_infra2:=true depth_module.infra_profile:=640x480x30 enable_color:=false enable_depth:=false enable_gyro:=true enable_accel:=true unite_imu_method:=2 </dev/null >"$logdir/camera.log" 2>&1 &
    source_pid=$!
    for _ in {1..20}; do grep -q 'RealSense Node Is Up' "$logdir/camera.log" && break; kill -0 "$source_pid" || exit 1; sleep 1; done
    grep -q 'RealSense Node Is Up' "$logdir/camera.log" || { tail "$logdir/camera.log"; exit 1; }
    ros2 param set /camera/camera depth_module.emitter_enabled 0 | tee "$logdir/emitter.log"
    grep -q 'Set parameter successful' "$logdir/emitter.log" || exit 1
fi
setsid "$binary" "$profile" --ros-args -r __ns:=/sirius_vio </dev/null >"$logdir/vio.log" 2>&1 &
vio_pid=$!
if [[ $mode == replay ]]; then
    for _ in {1..12}; do
        if ros2 node info /sirius_vio/run_subscribe_msckf >"$logdir/subscriptions.txt" 2>/dev/null &&
           grep -q 'infra2/image_rect_raw' "$logdir/subscriptions.txt"; then break; fi
        kill -0 "$vio_pid" || exit 1
        sleep 0.5
    done
    grep -q 'infra2/image_rect_raw' "$logdir/subscriptions.txt" || { echo "Stereo subscriptions unavailable" >&2; exit 1; }
    setsid ros2 bag play "$bag" --rate 1 </dev/null >"$logdir/play.log" 2>&1 &
    source_pid=$!
    wait "$source_pid"
    source_pid=
    sleep 1
    kill -0 "$vio_pid"
else
    wait "$vio_pid"
fi
