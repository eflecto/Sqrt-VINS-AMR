#!/bin/bash
set -eo pipefail
source env.sh
python3 - <<'PY'
from pathlib import Path
import shlex,subprocess
flags=(Path.home()/'sqrtvins_ws/build/ov_srvins/CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-fPIC','-O1','-shared']
for k in ['CXX_DEFINES =','CXX_INCLUDES =']:args+=shlex.split(next(l.split(' = ',1)[1] for l in flags if l.startswith(k)))
subprocess.run(args+['native-gate.cpp','-ldl','-o','native-gate.so'],check=True)
PY
env GAP_GYRO=.1 GAP_ACCEL=1 SAT_ANGLE=.06 LD_PRELOAD="$PWD/native-gate.so:$PWD/saturation.so" "$serial" ../w2-85/estimator_config.yaml ../input-85.bin native85.csv >native85.log 2>&1
sync native85.csv; touch N85_DONE
