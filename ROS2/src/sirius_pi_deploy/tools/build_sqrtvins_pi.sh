#!/usr/bin/env bash
set -e -o pipefail
base_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
pin=30fafc89d89cfb896d06fdaa68fbda8545e02e9f
ws="${1:-$HOME/sirius_sqrtvins_ws}"
src="$ws/src/sqrtVINS"
if [[ -e "$src" ]]; then
  echo "Отдельный каталог $src уже есть. Не изменяю его; используйте готовую сборку или новый workspace." >&2
  exit 1
fi
mkdir -p -- "$src"
git -C "$src" init
git -C "$src" remote add origin https://github.com/rpng/sqrtVINS
git -C "$src" fetch --depth 1 origin "$pin"
git -C "$src" checkout --detach FETCH_HEAD
python3 "$base_dir/sirius_gazebo_experiment/tools/prepare_sqrtvins_jazzy.py" "$src"
source /opt/ros/jazzy/setup.bash
export CMAKE_BUILD_PARALLEL_LEVEL="${CMAKE_BUILD_PARALLEL_LEVEL:-2}"
cd "$ws"
colcon build --executor sequential --packages-up-to ov_srvins --cmake-args -DCMAKE_BUILD_TYPE=Release
