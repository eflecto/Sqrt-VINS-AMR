#!/bin/bash
set -e
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"
source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NAV_INIT_POLICY=dynamic-only
root="$ws/recordings/2026-11-23"
cd "$root/window-study/hong"
./hong-replay nav30/estimator_config.yaml "$root/window-study/full.bin" nav30/full.csv > nav30/full.log 2>&1
