#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source ROS2/install/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=143 QT_X11_NO_MITSHM=1 LIBGL_ALWAYS_SOFTWARE=1
base="$1"
mkdir -p "$base"
root="$base/run"
test ! -e "$root"
rviz2 -d tools/sirius-live-review/sirius_live.rviz --ros-args -p use_sim_time:=true >"$base/RViz-live.log" 2>&1 &
rviz=$!
python3 tools/sirius-live-review/live_rviz.py --ros-args -p use_sim_time:=true >"$base/live-markers.log" 2>&1 &
side=$!
cap=0
cleanup() {
  if (( cap > 0 )); then kill -INT "$cap" 2>/dev/null || true; wait "$cap" || true; fi
  kill -TERM "$rviz" "$side" 2>/dev/null || true
  wait "$rviz" "$side" || true
}
trap cleanup EXIT
sleep 3
kill -0 "$rviz" "$side"
ffmpeg -nostdin -v error -f x11grab -framerate 20 -video_size 1440x900 -i "$DISPLAY" \
  -t 300 -an -c:v libx264 -preset ultrafast -threads 2 -crf 24 -pix_fmt yuv420p -movflags +faststart "$base/RViz-X11-live-source.mp4" &
cap=$!
# Record the graph on the same DDS domain while the robots and GUI are alive.
( sleep 14; { 
  timeout --kill-after=2s 6s ros2 node info /live_sirius_review || true
  timeout --kill-after=2s 6s ros2 topic info /sirius_gz/sensors/rgb/image --verbose || true
  timeout --kill-after=2s 6s ros2 topic info /clock --verbose || true
} >"$base/live-diagnostic.txt" 2>&1 ) &
probe=$!
set +e
bash ROS2/src/sirius_gazebo_experiment/test/run_gazebo_smoke.sh sqrtvins "$root" long 265 >"$base/witness.log" 2>&1
result=$?
set -e
kill -0 "$rviz" "$side"
kill -INT "$cap"
wait "$cap" || true
cap=0
wait "$probe" || true
cat "$base/witness.log"
if (( result == 0 )); then flag=PASS; else flag=PARTIAL; fi
printf '%s\n' "$flag" >"$base/acceptance.txt"
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames -show_entries format=duration,size -of json "$base/RViz-X11-live-source.mp4"
ffmpeg -v error -i "$base/RViz-X11-live-source.mp4" -f null -
if (( result == 0 )); then
  grep -q 'Live sidecar saw goal' "$base/live-markers.log"
  grep -q '/ov_srvins/odomimu' "$base/live-diagnostic.txt"
  grep -q '/sirius_gz/sensors/rgb/image' "$base/live-diagnostic.txt"
  grep -Eq 'parameter_bridge|ros_gz_bridge' "$base/live-diagnostic.txt"
fi
exit "$result"
