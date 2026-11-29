#!/bin/bash
set -eo pipefail
source env.sh
python3 saturation.py
python3 read.py ../full.bin gate | env LD_PRELOAD="$PWD/saturation.so" GAP_GYRO=0.1 GAP_ACCEL=1 SAT_ANGLE=0.06 "$serial" ../w2-85/estimator_config.yaml /dev/stdin sat-full.csv >sat-full.log 2>&1
touch SAT_DONE
