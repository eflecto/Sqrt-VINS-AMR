#!/bin/bash
set -e
source /opt/ros/jazzy/setup.bash
ws="$HOME/sqrtvins_ws"
source "$ws/install/ov_core/share/ov_core/local_setup.bash"
export LD_LIBRARY_PATH="$ws/deps/root/usr/lib/aarch64-linux-gnu:$ws/build/ov_srvins:${LD_LIBRARY_PATH:-}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NAV_INIT_POLICY=dynamic-only
root="$ws/recordings/2026-11-23"
cd "$root/window-study/hong"
test -x hong-replay && test -x test-controller
./test-controller --self-test > controller-test.log 2>&1 || { cat controller-test.log; exit 1; }
mkdir -p profile
cp "$ws/profiles/d435i-947122071240/"*.yaml profile/
sed -i 's/^init_dyn_use: false/init_dyn_use: true/' profile/estimator_config.yaml
./hong-replay profile/estimator_config.yaml "$root/window-study/input-85.bin" short.csv > short.log 2>&1
grep -E 'FINAL_HONG|\[hong-v1\]' short.log | tail -2
while ! test -f "$root/window-study/full.bin"; do sleep 2; done
./hong-replay profile/estimator_config.yaml "$root/window-study/full.bin" full.csv > full.log 2>&1
grep -E 'FINAL_HONG|\[hong-v1\]' full.log | tail -2