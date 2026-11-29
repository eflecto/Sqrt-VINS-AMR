#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
export ROS_DOMAIN_ID=79
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
here="$(cd "$(dirname "$0")" && pwd)"
bag="$1"
out="$(mktemp -d "$here/ros-XXXXXX")"
cd "$out"
printf '%s\n' "$out"
cat /sys/class/thermal/thermal_zone0/temp > temperature-start-mC
python3 -u "$here/ros_node.py" --out "$out/trajectory.csv" > node.log 2>&1 & node=$!
python3 -u "$here/witness.py" > witness.log 2>&1 & witness=$!
stop() {
    kill -TERM "$node" "$witness" 2>/dev/null || true
}
trap stop EXIT
sleep 4
kill -0 "$node" "$witness"
ros2 bag play "$bag" --rate 1.0 --topics /camera/camera/infra1/image_rect_raw /camera/camera/infra2/image_rect_raw >play.log 2>&1
sleep 2
kill -INT "$node" "$witness"
for pid in "$node" "$witness"; do
    for i in {1..20}; do
        kill -0 "$pid" 2>/dev/null || break
        sleep .15
    done
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" || true
done
cat /sys/class/thermal/thermal_zone0/temp > temperature-end-mC
wc -l trajectory.csv
cat node.log witness.log
touch FINISHED
