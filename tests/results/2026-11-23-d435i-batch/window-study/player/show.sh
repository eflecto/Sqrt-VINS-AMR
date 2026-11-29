#!/usr/bin/env bash
# Start the viewer on the active local GNOME desktop of the same Pi user.
set -euo pipefail
player_dir=$(cd "$(dirname "$0")" && pwd)
cd "$player_dir"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
test -S "$XDG_RUNTIME_DIR/bus"
while IFS= read -r assignment; do
  case "$assignment" in
    DISPLAY=*|WAYLAND_DISPLAY=*|XAUTHORITY=*|XDG_SESSION_TYPE=*) export "$assignment" ;;
  esac
done < <(systemctl --user show-environment)
: "${DISPLAY:?The local desktop has no Xwayland display}"
test -r "${XAUTHORITY:?The local desktop has no X11 authorization file}"
xwininfo -root >/dev/null
test -s playback.rviz
test -s controls.py
export ROS_DOMAIN_ID=88
rviz=sirius-first-walk-rviz
controls=sirius-first-walk-controls

launch() {
  local unit=$1 log=$2
  shift 2
  if systemctl --user is-active --quiet "$unit.service"; then
    return 0
  fi
  systemd-run --user --collect --unit="$unit" --working-directory="$player_dir" \
    --setenv="ROS_DOMAIN_ID=$ROS_DOMAIN_ID" --setenv="DISPLAY=$DISPLAY" --setenv="XAUTHORITY=$XAUTHORITY" \
    --property="StandardOutput=append:$player_dir/$log" --property="StandardError=append:$player_dir/$log" \
    /bin/bash -c 'source /opt/ros/jazzy/setup.bash && exec "$@"' bash "$@"
}

launch "$controls" controls.log env GDK_BACKEND=x11 /usr/bin/python3 "$player_dir/controls.py"
launch "$rviz" rviz.log env QT_QPA_PLATFORM=xcb /opt/ros/jazzy/bin/rviz2 -d "$player_dir/playback.rviz"
for _ in $(seq 1 24); do
  tree=$(xwininfo -root -tree)
  if grep -qi '"[^"]*rviz[^"]*".*rviz' <<< "$tree" && grep -q 'Сириус · Проигрыватель RViz' <<< "$tree"; then
    break
  fi
  if ! systemctl --user is-active --quiet "$rviz.service"; then
    # OGRE can fail to create a hardware GL context on some Pi desktop images.
    if [[ "${software_tried:-0}" == 1 ]]; then
      tail -30 "$player_dir/rviz.log" >&2
      exit 1
    fi
    software_tried=1
    launch "$rviz" rviz.log env LIBGL_ALWAYS_SOFTWARE=1 QT_QPA_PLATFORM=xcb \
      /opt/ros/jazzy/bin/rviz2 -d "$player_dir/playback.rviz"
  fi
  sleep 1
done
systemctl --user is-active "$rviz.service" "$controls.service"
windows=$(xwininfo -root -tree)
grep -i 'rviz' <<< "$windows" | head -12
grep -q 'Сириус · Проигрыватель RViz' <<< "$windows"
grep -qi '"[^"]*rviz[^"]*".*rviz' <<< "$windows"
GDK_BACKEND=x11 /usr/bin/python3 - <<'PY'
import re
import subprocess
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkX11
tree = subprocess.check_output(["xwininfo", "-root", "-tree"]).decode()
row = next(line for line in tree.splitlines() if ' - RViz"' in line and '("rviz2"' in line)
xid = int(re.search(r"0x[0-9a-f]+", row).group(), 16)
display = Gdk.Display.get_default()
GdkX11.X11Window.foreign_new_for_display(display, xid).maximize()
display.sync()
PY
