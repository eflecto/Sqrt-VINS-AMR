#!/usr/bin/env bash
set -eo pipefail
source env.sh
env LD_PRELOAD="$PWD/coast.so" GAP_GYRO=.25 GAP_ACCEL=1.5 "$serial" ../w2-85/estimator_config.yaml ../full.bin c025-full.csv >c025-full.log 2>&1
touch C_FULL_DONE
