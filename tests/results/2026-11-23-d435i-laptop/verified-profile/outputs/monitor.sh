#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/jazzy/setup.bash; source ~/sqrtvins_ws/install/ov_core/share/ov_core/local_setup.bash; export LD_LIBRARY_PATH=$HOME/sqrtvins_ws/deps/root/usr/lib/aarch64-linux-gnu:$HOME/sqrtvins_ws/build/ov_srvins:${LD_LIBRARY_PATH:-} OPENBLAS_NUM_THREADS=1
export ROS_DOMAIN_ID=77
python3 observe.py 89 & observer=$!
trap 'kill "$observer" 2>/dev/null || true' EXIT
bash ~/sqrtvins_ws/checks/start_sqrtvins_bench.sh --bag ~/sqrtvins_ws/laptop-20261123-133234/vio-mcap-backend-m14
wait "$observer"
