#!/bin/bash
set -e
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"; source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
python3 trace_window.py
for n in 2 3 4 6 8; do
 echo -n "$n "; LD_PRELOAD="$PWD/window_probe.so" ../noise-study-pJWJ/serial "fixed_w$n/estimator_config.yaml" ../filter-study-r1/fixed40.bin probe-tmp.csv | grep WINDOW_COUNT
done > window-counts.txt
