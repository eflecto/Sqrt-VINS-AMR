#!/usr/bin/env bash
set -eo pipefail
script_dir="$(cd "$(dirname "$0")" && pwd)"
python_bin="${PYTHON:-python3}"
if [[ -f /opt/ros/jazzy/setup.bash ]]; then source /opt/ros/jazzy/setup.bash; fi
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
if (( $# > 2 )); then echo "Usage: $0 [closed-bag-or-capture-directory [output-directory]]" >&2; exit 2; fi
if [[ -n "${1:-}" ]]; then selected="$(realpath "$1")"; else selected="$("$python_bin" "$script_dir/latest_field.py")"; fi
if [[ -f "$selected/metadata.yaml" ]]; then
    source_dir="$selected"
elif [[ -f "$selected/stereo-imu/metadata.yaml" ]]; then
    source_dir="$selected/stereo-imu"
else
    # Recovery is qualified by its own bag metadata. original/ and partial files stay out of the index.
    shopt -s nullglob
    recovered=()
    for candidate in "$selected"/*recover*/ "$selected"/*index*/; do
        [[ -f "$candidate/metadata.yaml" ]] || continue
        canon="$(realpath "$candidate")"
        if [[ " ${recovered[*]} " != *" $canon "* ]]; then recovered+=("$canon"); fi
    done
    if (( ${#recovered[@]} != 1 )); then
        echo "Specify one closed or reindexed bag containing metadata.yaml: $selected" >&2
        exit 2
    fi
    source_dir="${recovered[0]}"
fi
part="$(basename "$(dirname "$source_dir")")"
if [[ "$part" =~ ^pi-d435i-([0-9]{6})-[0-9]+$ ]]; then part="${BASH_REMATCH[1]}"; else part="$(basename "$source_dir")"; fi
output="${2:-$script_dir/$part}"
echo "Input: $source_dir; output: $output"
mkdir -p "$output"
exec 9>"$output/.export.lock"
flock --exclusive 9
if [[ -f "$output/source.path" && "$(cat "$output/source.path")" != "$source_dir" ]]; then
    echo "Existing export in $output has a different input; choose its own output directory" >&2; exit 2
fi
if [[ -f "$output/checksums.sha256" ]]; then
    (cd "$output" && sha256sum --check --status checksums.sha256)
    exit
fi
printf '%s\n' "$source_dir" >"$output/source.path"
if [[ ! -f "$output/summary.json" ]]; then
    backup="$(dirname "$output")/images-before-reboot"
    if [[ -s "$backup/left.avi" && -s "$backup/left.csv" ]]; then
        if ! nice -n 12 "$python_bin" "$script_dir/recover_export.py" "$source_dir" "$backup" "$output" >"$output/recovery.log" 2>&1; then
            echo "Overlap verification failed; starting a full export. See $output/recovery.log" >&2
        fi
    fi
    if [[ ! -f "$output/summary.json" ]]; then
        nice -n 12 "$python_bin" "$script_dir/export_field.py" "$source_dir" "$output" >"$output/export.log" 2>&1
    fi
fi
(cd "$output" && sha256sum left.avi *.csv summary.json >checksums.sha256.part && mv checksums.sha256.part checksums.sha256)
