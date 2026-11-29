#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"; source ../../gap-test/env.sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset NAV_INIT_POLICY
trap 'rc=$?; echo "$rc" >run.code; sync -f run.code; exit "$rc"' EXIT
python3 build_trace.py
python3 ../extract.py ../../../results/d435i-20261123-154128-020646/stereo-imu /dev/stdout | python3 ../gate_stream.py | env GAP_GYRO=0.1 GAP_ACCEL=1 SAT_ANGLE=0.06 LD_PRELOAD="$PWD/trace.so:$PWD/../../gap-test/saturation.so" ../../gap-test/orientation/serial "$PWD/estimator_config.yaml" /dev/stdin "$PWD/state.pending.csv" >vio.log 2>&1
grep -q STATIC_SUCCESS vio.log
sync -f state.pending.csv
mv state.pending.csv state.csv
sha256sum state.csv >state.sha256
printf 'complete\n' >run.exit
sync -f .
