#!/usr/bin/env bash
set -eo pipefail
root=/home/sirius_robot/sqrtvins_ws/laptop-20261123-133234; study=/home/sirius_robot/sqrtvins_ws/laptop-20261123-133234/noise-study-pJWJ; cd "$root"
ws="$HOME/sqrtvins_ws"
source /opt/ros/jazzy/setup.bash; source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}" ROS_DOMAIN_ID=72
work=$(mktemp -d "$study/ros-$1-XXXX"); cd "$work"; echo "$work"
setsid "$ws/build/ov_srvins/run_subscribe_msckf" "$study/$1/estimator_config.yaml" --ros-args -r __ns:=/sirius_vio < /dev/null >vio.log 2>&1 & vio=$!
trap 'kill -INT -- "-$vio" 2>/dev/null || true;wait "$vio" 2>/dev/null || true' EXIT
python3 "$root/witness.py" 83 >witness.log 2>&1 & w=$!
sleep 3
ros2 bag play "$root/vio-mcap" >play.log 2>&1
wait "$w"; cat summary.json
