#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
while ! grep -q BUILD_OK transport/build.log; do if grep -Eq 'Traceback|error:' transport/build.log; then tail -15 transport/build.log; exit 1; fi; sleep 2; done
profile="$PWD/synchronous4/estimator_config.yaml"; bag="$PWD/../vio-mcap-backend-m14"
for i in 1 2 3; do ./ros-transport.sh "$profile" "$bag" "sync$i" 83; done
./ros-transport.sh "$profile" "$HOME/sqrtvins_ws/static-20261123-130917-9rXG/bag" sync-still 36
