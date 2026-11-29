#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
source env.sh
python3 read.py ../full.bin gate | env GAP_GYRO=0.1 GAP_ACCEL=1 SAT_ANGLE=0.06 LD_PRELOAD="$PWD/saturation.so" NAV_INIT_POLICY=dynamic-only ../hong/rot-replay ../hong/nav30/estimator_config.yaml /dev/stdin "$PWD/hong-sat-rotation/hong-full.csv" >"$PWD/hong-sat-rotation/hong-full.log" 2>&1
printf '0\n' > hong-sat-rotation/hong-full.exit
