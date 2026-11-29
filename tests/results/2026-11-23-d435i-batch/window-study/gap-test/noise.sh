#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"; source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
serial="$ws/laptop-20261123-133234/noise-study-pJWJ/serial"
python3 build_gap.py
for spec in '0.3 2 g03' '0.7 4 g07' '0.1 1 g01'; do
 read -r G A label <<< "$spec"
 python3 read.py ../input-85.bin gate | env GAP_GYRO="$G" GAP_ACCEL="$A" LD_PRELOAD="$PWD/gap.so" "$serial" ../w2-85/estimator_config.yaml /dev/stdin "$label.csv" >"$label.log" 2>&1
done
touch Q_DONE
