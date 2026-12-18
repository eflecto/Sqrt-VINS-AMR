#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source "${SIRIUS_INSTALL:-ROS2/install}/setup.bash"
root="${1:-/tmp/sirius-stereo-fault-$$}"
test ! -e "$root"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=109
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
if [[ -z "${XDG_RUNTIME_DIR:-}" ]]; then export XDG_RUNTIME_DIR; XDG_RUNTIME_DIR=$(mktemp -d -t sirius-xdg-XXXXXX); fi
python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execvp(sys.argv[1], sys.argv[1:])' \
  ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:=sqrtvins \
    fault_drop_right_after_s:=9.0 rgb_video:=false output:="$root" >"$root.launch.log" 2>&1 &
pid=$!
cleanup() {
  if kill -0 "$pid" 2>/dev/null; then kill -INT "$pid" || true; fi
  for _ in {1..30}; do
    kill -0 "$pid" 2>/dev/null || break
    sleep .5
  done
  if kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid" || true; fi
  wait "$pid" || true
}
trap cleanup EXIT
set +e
python3 ROS2/src/sirius_gazebo_experiment/test/stereo_fault_smoke.py >"$root.check.log" 2>&1
status=$?
cleanup
trap - EXIT
set -e
cat "$root.check.log"
if (( status != 0 )); then tail -100 "$root.launch.log"; exit "$status"; fi
