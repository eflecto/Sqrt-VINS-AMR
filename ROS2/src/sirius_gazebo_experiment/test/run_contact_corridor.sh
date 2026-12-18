#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
source "${SIRIUS_INSTALL:-ROS2/install}/setup.bash"
mode="$1"
root="$2"
distance="$3"
timeout="$4"
[[ "$mode" == corridor_contact_probe || "$mode" == corridor_contact_endurance || "$mode" == corridor_contact_fixture ]]
test ! -e "$root"
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=116
export LIBGL_ALWAYS_SOFTWARE="${LIBGL_ALWAYS_SOFTWARE:-1}"
export XDG_RUNTIME_DIR
XDG_RUNTIME_DIR=$(mktemp -d -t sirius-endurance-xdg-XXXXXX)
python3 -c 'import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_DFL); os.execvp(sys.argv[1],sys.argv[1:])' \
    ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py \
    pose_source:=sqrtvins profile:="$mode" output:="$root" audit_bag:="${SIRIUS_RAW_AUDIT:-false}" sim_seed:="${SIRIUS_GZ_SEED:-}" survey_scene:="${SIRIUS_SURVEY_SCENE:-false}" survey_aid:="${SIRIUS_SURVEY_AID:-false}" >"$root.launch.log" 2>&1 &
pid=$!
cleanup() {
  if kill -0 "$pid" 2>/dev/null; then kill -INT "$pid" || true; fi
  for _ in {1..60}; do
    kill -0 "$pid" 2>/dev/null || break
    sleep .5
  done
  if kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid" || true; fi
  wait "$pid" || true
}
trap cleanup EXIT
set +e
extra=()
if [[ "$mode" == corridor_contact_fixture ]]; then extra=(--expect-fixture-contact); fi
SIRIUS_DIAGNOSTIC_EARLY_STOP=0 SIRIUS_ALIGNMENT_CSV="$root.aligned.csv" python3 ROS2/src/sirius_gazebo_experiment/test/witness_contact_corridor.py "${extra[@]}" \
  --distance-m "$distance" --timeout "$timeout" --out "$root.check.json" 2>&1 | tee "$root.witness.log"
status=${PIPESTATUS[0]}
cleanup
trap - EXIT
set -e
for prefix in RGBVideo SQRTVINS_TrackHist; do
  if test -s "$root/${prefix}_log.mp4"; then
    ffmpeg -v error -i "$root/${prefix}_log.mp4" -f null - || status=1
  elif (( status == 0 )); then
    status=1
  fi
done
if (( status != 0 )); then tail -50 "$root.launch.log"; exit "$status"; fi
