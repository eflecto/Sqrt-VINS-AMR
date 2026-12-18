#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
if [[ -f ROS2/install/setup.bash ]]; then source ROS2/install/setup.bash; fi
export PYTHONPATH="$PWD/ROS2/src/sirius_gazebo_experiment:$PWD/ROS2/src/sirius_control_experiment${PYTHONPATH:+:$PYTHONPATH}"
export ROS_DOMAIN_ID=153 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST LIBGL_ALWAYS_SOFTWARE=1 QT_X11_NO_MITSHM=1
export XDG_RUNTIME_DIR
XDG_RUNTIME_DIR=$(mktemp -d -t sirius-replay-xdg-XXXXXX)
archive="$1"
result="$2"
test -s "$archive/RGBVideo_log.mp4"
rviz2 -d tools/sirius-endurance-review/endurance_replay.rviz --ros-args -p use_sim_time:=true >"$archive/RViz-endurance-replay-window.log" 2>&1 &
viewer=$!
capture=0
clean() {
 code=$?
 if (( capture > 0 )); then kill -INT "$capture" 2>/dev/null || true; wait "$capture" || true; fi
 kill -TERM "$viewer" 2>/dev/null || true
 wait "$viewer" || true
 if (( code != 0 )); then tail -30 "$archive/RViz-endurance-replay-window.log" >&2 || true; fi
}
trap clean EXIT
sleep 4
kill -0 "$viewer"
ffmpeg -nostdin -v error -f x11grab -framerate 25 -video_size 1440x900 -i "$DISPLAY" \
    -t 160 -an -c:v libx264 -preset ultrafast -threads 2 -crf 22 -pix_fmt yuv420p -movflags +faststart \
    "$archive/RViz-Endurance-REPLAY.mp4" &
capture=$!
timeout --kill-after=5s 130s python3 tools/sirius-endurance-review/replay.py "$archive" --result "$result"
kill -0 "$viewer"
kill -INT "$capture"
wait "$capture" || true
capture=0
ffmpeg -v error -i "$archive/RViz-Endurance-REPLAY.mp4" -f null -
