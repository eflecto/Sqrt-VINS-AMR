#!/usr/bin/env bash
set -eo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
recordings="$HOME/sqrtvins_ws/recordings/2026-11-23"
ref="$recordings/window-study/hong-154128/static-4s"
gap="$recordings/window-study/gap-test"
source /opt/ros/jazzy/setup.bash
source "$HOME/sqrtvins_ws/install/setup.bash"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
unset NAV_INIT_POLICY

cd "$root"
if [[ "$#" -eq 2 ]]; then
    bag="$(realpath "$1")"
    dir="$(realpath -m "$2")"
    [[ -f "$bag/metadata.yaml" ]] || { echo "No closed metadata for $bag"; exit 7; }
elif [[ "$#" -eq 0 ]]; then
    folder="$(realpath "$(cat "$HOME/sqrtvins_ws/recordings/.d435i-current")")"
    part="$(basename "$folder" | cut -d- -f3)"
    [[ "$(dirname "$folder")" == "$recordings" && "$part" =~ ^[0-9]{6}$ ]]
    printf '%s\n' "$folder" >"$root/../selected-capture"
    echo "Selected latest capture $folder"
    bag="$folder/stereo-imu"
    while [[ ! -f "$bag/metadata.yaml" ]] && systemctl --user is-active --quiet sirius-d435i-record; do sleep 5; done
    if [[ ! -f "$bag/metadata.yaml" && -f "$folder/stereo-imu-recovered/metadata.yaml" ]]; then bag="$folder/stereo-imu-recovered"; fi
    [[ -f "$bag/metadata.yaml" ]] || { echo "No closed metadata for $bag"; exit 7; }
    dir="$(realpath -m "$root/../$part")"
else
    echo "Usage: bash run.sh [ABS_BAG ABS_OUTPUT]" >&2
    exit 2
fi
case "$dir/" in "$bag/"*) echo "The output directory must be outside the input bag" >&2; exit 2;; esac
if [[ ! -x "$root/serial" || "$root/serial.cpp" -nt "$root/serial" ]]; then python3 build.py; fi
mkdir -p "$dir"
cd "$dir"
if [[ -e bag.path && "$(cat bag.path)" != "$bag" ]]; then echo "Output belongs to another recording" >&2; exit 2; fi
if [[ -e run.code && "$(cat run.code)" == 0 ]] && sha256sum -c sha256.txt; then exit 0; fi
cp "$ref/"*.yaml .
cp "$bag/metadata.yaml" bag-metadata.yaml
printf '%s\n' "$bag" >bag.path
echo "Starting $bag $(date -Iseconds)"
set +e
python3 "$root/read_field.py" "$bag" 3>&1 1>reader.log 2>&1 | \
  env GAP_GYRO=0.1 GAP_ACCEL=1 SAT_ANGLE=.06 LD_PRELOAD="$ref/trace.so:$gap/saturation.so" \
  "$root/serial" "$dir/estimator_config.yaml" "$dir/state.csv" "$dir/tracks.csv" >vio.log 2>&1
codes=("${PIPESTATUS[@]}")
set -e
if [[ "${codes[0]}" != 0 || "${codes[1]}" != 0 ]]; then
    printf 'Reader=%s, VIO=%s\n' "${codes[0]}" "${codes[1]}" >run.code
    exit 8
fi
gzip -1 -f tracks.csv
python3 "$root/summarize.py" .
sha256sum state.csv tracks.csv.gz input.json metrics.json >sha256.txt
echo 0 >run.code
echo "Completed $bag $(date -Iseconds)"
