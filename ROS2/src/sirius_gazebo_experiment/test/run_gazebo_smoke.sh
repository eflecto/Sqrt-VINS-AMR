#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source "${SIRIUS_INSTALL:-ROS2/install}/setup.bash"
src="${1:-truth_smoke}"
root="${2:-/tmp/sirius-gazebo-smoke-${src}-$$}"
profile="${3:-short}"
max_wall="${4:-240}"
test ! -e "$root"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-108}"
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
if [[ -z "${XDG_RUNTIME_DIR:-}" ]]; then
  export XDG_RUNTIME_DIR
  XDG_RUNTIME_DIR=$(mktemp -d -t sirius-xdg-XXXXXX)
fi
# Non-interactive Bash starts background jobs with SIGINT ignored. Reset it
# *before* exec so the launch service can forward a graceful shutdown.
python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execvp(sys.argv[1], sys.argv[1:])' \
  ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:="$src" profile:="$profile" output:="$root" \
    >"$root.launch.log" 2>&1 &
pid=$!
cleanup() {
  if kill -0 "$pid" 2>/dev/null; then kill -INT "$pid" || true; fi
  for _ in {1..50}; do
    kill -0 "$pid" 2>/dev/null || break
    sleep .5
  done
  if kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid" || true; fi
  wait "$pid" || true
}
trap cleanup EXIT
set +e
python3 ROS2/src/sirius_gazebo_experiment/test/gazebo_smoke.py --source "$src" --profile "$profile" --timeout "$max_wall" >"$root.check.json" 2>&1
status=$?
cleanup
trap - EXIT
set -e
cat "$root.check.json"
if (( status != 0 )); then tail -100 "$root.launch.log"; exit "$status"; fi
for file in IMU_log.csv IMU_filtered.csv Observer_log.csv Control_log.csv Gazebo_ground_truth.csv RGBVideo_timestamps.csv; do
  test "$(wc -l <"$root/$file")" -gt 30
done
if [[ "$src" == sqrtvins ]]; then
  test "$(wc -l <"$root/SQRTVINS_pose.csv")" -gt 60
  test "$(wc -l <"$root/SQRTVINS_propagated.csv")" -gt 180
fi
test -s "$root/RGBVideo_result.txt"
grep -q "error=None" "$root/RGBVideo_result.txt"
ffprobe -v error -show_streams "$root/RGBVideo_log.mp4"
ffmpeg -v error -i "$root/RGBVideo_log.mp4" -f null -
if [[ "$profile" == long ]]; then
  test -s "$root/SQRTVINS_TrackHist_result.txt"
  grep -q "error=None" "$root/SQRTVINS_TrackHist_result.txt"
  ffprobe -v error -show_entries stream=width,height,nb_frames "$root/SQRTVINS_TrackHist_log.mp4"
  ffmpeg -v error -i "$root/SQRTVINS_TrackHist_log.mp4" -f null -
fi
