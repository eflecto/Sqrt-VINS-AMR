#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source "${SIRIUS_INSTALL:-ROS2/install}/setup.bash"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=140 QT_X11_NO_MITSHM=1
export LIBGL_ALWAYS_SOFTWARE=1
root="$1"
state="$2"
test -s "$root/SQRTVINS_pose.csv"
rviz2 -d ROS2/src/sirius_gazebo_experiment/test/sirius_review.rviz --ros-args -p use_sim_time:=true >"$root/RViz_window.log" 2>&1 &
viewer=$!
capture=0
cleanup() {
  if (( capture > 0 )); then kill -INT "$capture" 2>/dev/null || true; wait "$capture" || true; fi
  kill -TERM "$viewer" 2>/dev/null || true; wait "$viewer" || true
}
trap cleanup EXIT
sleep 4
kill -0 "$viewer"
ffmpeg -nostdin -v error -f x11grab -framerate 25 -video_size 1280x720 -i "$DISPLAY" \
    -an -c:v libx264 -preset ultrafast -threads 2 -crf 22 -pix_fmt yuv420p -movflags +faststart "$root/RViz_log.mp4" &
capture=$!
python3 ROS2/src/sirius_gazebo_experiment/test/replay_rviz.py "$root" --status "$state" >"$root/RViz_replay.log" 2>&1
kill -0 "$viewer"
kill -INT "$capture"
wait "$capture" || true
capture=0
ffprobe -v error -show_entries stream=width,height,nb_frames "$root/RViz_log.mp4"
ffmpeg -v error -i "$root/RViz_log.mp4" -f null -
