#!/usr/bin/env bash
set -eo pipefail
source env.sh
python3 read.py ../input-85.bin inj_gate | env GAP_GYRO=0.3 GAP_ACCEL=2 LD_PRELOAD="$PWD/gap.so" "$serial" ../w2-85/estimator_config.yaml /dev/stdin g03-inj.csv >g03-inj.log 2>&1
touch INJ_DONE
