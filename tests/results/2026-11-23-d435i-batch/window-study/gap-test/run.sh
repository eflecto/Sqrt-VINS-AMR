#!/bin/bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"; source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
serial="$ws/laptop-20261123-133234/noise-study-pJWJ/serial"
for mode in gate inj_gate inj_raw; do
 python3 read.py ../input-85.bin "$mode" | "$serial" ../w2-85/estimator_config.yaml /dev/stdin "$mode.csv" >"$mode.log" 2>&1
done
touch DONE
