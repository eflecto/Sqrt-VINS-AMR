# Sirius: broad Gazebo corridor network
This branch is separate from the stadium run. The usable area of corridor slabs, excluding the wall footprints, is 14,324.4 m² versus about 955.3 m² on the stadium floor after subtracting its small obstacle footprints: about 15×. The overall floor is 186 × 114 m. More than 2 km of closed planned centreline and nine districts are present; the first probe samples three districts and the first turning corridor. See generated corridor_map.json and corridor_plan.csv.

The embedded wall feature panels, trim, floor marks and lighting are actual Gazebo assets. No marks are added over video. Raw stereo and RGB still run at 30 Hz and IMU 200 Hz. The controller has no Gazebo truth subscription. The simulator target 0.90 m/s refers to straights, 0.63 in turns, 12 rad/s wheel limit, existing freshness and estimate corridor protections. The read-only diagnostic validates physical pose, signed motion, spatial coverage, timestamped VIO, yaw and position drift after one initial alignment. No relocalization, feedback from Gazebo truth, or resetting. The short probe is not a 7 km claim.

```bash
source /opt/ros/jazzy/setup.bash
source ROS2/install/setup.bash
ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:=sqrtvins profile:=corridor_probe
```
Install scipy for this profile (on Ubuntu: python3-scipy). This changes only route search, not VIO. The CI also installs official Jazzy / Gazebo Harmonic packages and builds the pinned estimator from source.
