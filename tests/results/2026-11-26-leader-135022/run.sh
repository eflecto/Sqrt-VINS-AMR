#!/bin/bash
set -eo pipefail
cd /home/sirius_robot/sqrtvins_ws/results/pi-d435i-135022-068351
while [[ ! -f vio/run.code || ! -f extract.json ]]; do sleep 4; done
grep -qx 0 vio/run.code
source /opt/ros/jazzy/setup.bash
source ~/sirius_ws/install/setup.bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
B=~/sirius_ws/benchmarks/runtime-20261121
"$B/venv/bin/python" replay.py --stride 1 --field-dir . --rotate180 --duration 124 --out bench.json
"$B/venv/bin/python" replay.py --stride 1 --field-dir . --rotate180 --arm-at 124 --paced
python3 summary.py
python3 render.py
ffprobe -v error -show_entries stream=nb_frames,duration,avg_frame_rate -of compact leader.mp4
