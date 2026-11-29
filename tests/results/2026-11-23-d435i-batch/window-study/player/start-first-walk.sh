#!/bin/bash
set -e
cd "$(dirname "$0")"
export ROS_DOMAIN_ID=88 OPENBLAS_NUM_THREADS=1
source /opt/ros/jazzy/setup.bash
if ! systemctl --user is-active --quiet sirius-first-walk-publisher.service; then
 systemd-run --user --collect --unit=sirius-first-walk-publisher --working-directory="$PWD" --setenv=ROS_DOMAIN_ID=88 --setenv=OPENBLAS_NUM_THREADS=1 --property="StandardOutput=append:$PWD/publisher.log" --property="StandardError=append:$PWD/publisher.log" /bin/bash -c 'source /opt/ros/jazzy/setup.bash; exec /usr/bin/python3 -u publish.py'
fi
bash show.sh
