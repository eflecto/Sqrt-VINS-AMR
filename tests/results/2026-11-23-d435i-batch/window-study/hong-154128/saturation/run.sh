#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
source ../../gap-test/env.sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NAV_INIT_POLICY=dynamic-only
python3 ../extract.py ../../../results/d435i-20261123-154128-020646/stereo-imu /dev/stdout |
 python3 ../gate_stream.py |
 env GAP_GYRO=0.1 GAP_ACCEL=1 SAT_ANGLE=0.06 LD_PRELOAD="$PWD/../../gap-test/saturation.so" ../../hong/rot-replay ../../hong/nav30/estimator_config.yaml /dev/stdin "$PWD/state.pending.csv" > vio.log 2>&1
grep -q 'FINAL_HONG' vio.log
sync -f state.pending.csv
mv state.pending.csv state.csv
printf 'complete\n' > run.exit
sync -f .
