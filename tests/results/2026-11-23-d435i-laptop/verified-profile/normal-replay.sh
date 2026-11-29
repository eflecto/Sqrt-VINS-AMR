#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"; study=$PWD
source /opt/ros/jazzy/setup.bash; source ~/sqrtvins_ws/install/ov_core/share/ov_core/local_setup.bash; export LD_LIBRARY_PATH=$HOME/sqrtvins_ws/deps/root/usr/lib/aarch64-linux-gnu:$HOME/sqrtvins_ws/build/ov_srvins:${LD_LIBRARY_PATH:-} OPENBLAS_NUM_THREADS=1
export ROS_DOMAIN_ID=75
work=$(mktemp -d "$study/ros-launcher-XXXX"); cd "$work"
python3 "$study/../witness.py" 96 > witness.log 2>&1 & witness=$!
trap 'kill "$witness" 2>/dev/null || true' EXIT
bash "$HOME/sqrtvins_ws/checks/start_sqrtvins_bench.sh" --bag "$study/../vio-mcap-backend-m14" >runner.log 2>&1
wait "$witness"
python3 - <<'PY'
import json,numpy as np
from pathlib import Path
r=np.genfromtxt('trajectory.csv',delimiter=',',names=True)
p=np.stack([r[k]-r[k][0] for k in ('x_m','y_m','z_m')],axis=1)
d={'run':Path.cwd().name,'n':len(r),'span_s':(r['stamp_ns'][-1]-r['stamp_ns'][0])*1e-9,'max':np.abs(p).max(axis=0).tolist(),'end':p[-1].tolist(),'finite':bool(np.isfinite(p).all())}
Path('axes.json').write_text(json.dumps(d,indent=2)+'\n');print(d)
PY
