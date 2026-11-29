#!/bin/bash
set -e
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"; source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 dynamic_offsets.py > dynamic.jsonl 2>dynerr
