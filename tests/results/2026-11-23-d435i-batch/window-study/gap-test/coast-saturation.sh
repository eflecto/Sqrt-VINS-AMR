#!/usr/bin/env bash
set -eo pipefail
source env.sh
env LD_PRELOAD="$PWD/coast.so:$PWD/saturation.so" GAP_GYRO=.25 GAP_ACCEL=1.5 SAT_ANGLE=.06 "$serial" ../w2-85/estimator_config.yaml ../full.bin coast-sat-full.csv >coast-sat-full.log 2>&1
touch C_SAT_DONE
