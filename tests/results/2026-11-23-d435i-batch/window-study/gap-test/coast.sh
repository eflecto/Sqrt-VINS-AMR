#!/usr/bin/env bash
set -eo pipefail
source env.sh
python3 build_coast.py
for params in '0.25 1.5 c025' '0.07 0.5 c007' '0.6 3 c06'; do
 read -r g a name <<< "$params"
 env LD_PRELOAD="$PWD/coast.so" GAP_GYRO="$g" GAP_ACCEL="$a" "$serial" ../w2-85/estimator_config.yaml ../input-85.bin "$name.csv" >"$name.log" 2>&1
done
touch C_DONE
