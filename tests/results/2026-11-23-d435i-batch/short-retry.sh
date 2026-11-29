#!/usr/bin/env bash
set -eo pipefail
root="$HOME/sqrtvins_ws/recordings/2026-11-23"
d="$root/results/d435i-20261123-133156-993227"
mkdir -p "$d/init-2s/profile"
cd "$d/init-2s"
cp "$HOME/sqrtvins_ws/profiles/d435i-947122071240/"*.yaml profile/
sed -i 's/^init_window_time: 4.0$/init_window_time: 2.0/' profile/estimator_config.yaml
grep -q '^init_window_time: 2.0' profile/estimator_config.yaml
sed 's@^profile=.*@profile="'$PWD'/profile/estimator_config.yaml"@' "$HOME/sqrtvins_ws/checks/start_sqrtvins_bench.sh" > launch.sh
export ROS_DOMAIN_ID=86
source /opt/ros/jazzy/setup.bash
python3 "$root/tools/watch.py" >watch.log 2>&1 & obs=$!
trap 'kill -TERM "$obs" 2>/dev/null || true; wait "$obs" 2>/dev/null || true' EXIT
for _ in {1..50}; do test -e watch-ready && break; sleep .15; done
bash launch.sh --bag "$d/stereo-imu" > replay.log 2>&1
