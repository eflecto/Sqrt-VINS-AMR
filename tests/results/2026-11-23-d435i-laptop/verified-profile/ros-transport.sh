#!/usr/bin/env bash
set -eo pipefail
study=$(cd "$(dirname "$0")" && pwd)
root=$(dirname "$study")
config=$1; bag=$2; tag=$3; duration=${4:-83}; rate=${5:-1}
ws="$HOME/sqrtvins_ws"
source /opt/ros/jazzy/setup.bash; source ~/sqrtvins_ws/install/ov_core/share/ov_core/local_setup.bash; export LD_LIBRARY_PATH=$HOME/sqrtvins_ws/deps/root/usr/lib/aarch64-linux-gnu:$HOME/sqrtvins_ws/build/ov_srvins:${LD_LIBRARY_PATH:-} OPENBLAS_NUM_THREADS=1
export LD_LIBRARY_PATH="$study/transport:$LD_LIBRARY_PATH"
export ROS_DOMAIN_ID=74
work=$(mktemp -d "$study/ros-$tag-XXXX")
cd "$work"
setsid "$study/transport/run_subscribe_msckf" "$config" --ros-args -r __ns:=/sirius_vio </dev/null >vio.log 2>&1 & vio=$!
trap 'kill -INT -- "-$vio" 2>/dev/null || true;wait "$vio" 2>/dev/null || true' EXIT
python3 "$root/witness.py" "$duration" >witness.log 2>&1 & witness=$!
sleep 3
ros2 bag play "$bag" --rate "$rate" >play.log 2>&1
wait "$witness"
python3 - "$work" <<'PY'
import json,sys,numpy as np
from pathlib import Path
f=Path(sys.argv[1]); r=np.genfromtxt(f/'trajectory.csv',names=True,delimiter=',')
if not r.size: print('No poses');sys.exit(3)
p=np.column_stack([r[x] for x in ('x_m','y_m','z_m')]);p-=p[0].copy();summary={'run':f.name,'n':len(r),'span_s':(r['stamp_ns'][-1]-r['stamp_ns'][0])/1e9,'max':np.abs(p).max(axis=0).tolist(),'end':p[-1].tolist(),'finite':bool(np.isfinite(p).all())}
print(summary);(f/'axes.json').write_text(json.dumps(summary,indent=2)+'\n')
PY

