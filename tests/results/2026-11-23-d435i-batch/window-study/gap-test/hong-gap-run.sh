#!/bin/bash
set -eo pipefail
cd "$(dirname "$0")"
source env.sh
python3 read.py ../full.bin gate | env GAP_GYRO=0.3 GAP_ACCEL=2 LD_PRELOAD="$PWD/gap.so" NAV_INIT_POLICY=dynamic-only ../hong/hong-replay ../hong/nav30/estimator_config.yaml /dev/stdin "$PWD/hong-full.csv" >"$PWD/hong-full.log" 2>&1
printf '0\n' > hong-full.exit
