# Sirius: broad Gazebo corridor network
This branch is separate from the stadium run. The usable area of corridor slabs, excluding the wall footprints, is 14,324.4 m² versus about 955.3 m² on the stadium floor after subtracting its small obstacle footprints: about 15×. The overall floor is 186 × 114 m. More than 2 km of closed planned centreline and nine districts are present; the first probe samples three districts and the first turning corridor. See generated corridor_map.json and corridor_plan.csv.

The embedded wall feature panels, trim, floor marks and lighting are actual Gazebo assets. No marks are added over video. Raw stereo and RGB still run at 30 Hz and IMU 200 Hz. The controller has no Gazebo truth subscription. The simulator target 0.90 m/s refers to straights, 0.63 in turns, 12 rad/s wheel limit, existing freshness and estimate corridor protections. The read-only diagnostic validates physical pose, signed motion, spatial coverage, timestamped VIO, yaw and position drift after one initial alignment. No relocalization, feedback from Gazebo truth, or resetting. The short probe is not a 7 km claim.

```bash
source /opt/ros/jazzy/setup.bash
source ROS2/install/setup.bash
ros2 launch sirius_gazebo_experiment sirius_gazebo.launch.py pose_source:=sqrtvins profile:=corridor_probe
```
Install scipy for this profile (on Ubuntu: python3-scipy). This changes only route search, not VIO. The CI also installs official Jazzy / Gazebo Harmonic packages and builds the pinned estimator from source.

## Gazebo-only contact-stop profiles

- `corridor_contact_fixture` adds a marked physical test wall and one wheel-contact probe to prove that floor contacts do not stop the test. The test fixture is absent from the main course.
- `corridor_contact_probe` and `corridor_contact_endurance` react to actual Gazebo contact messages for a Sirius collision and one of the corridor wall collisions. Normal floor contacts are filtered. A valid geometric estimate outside the prior envelope is logged but is not a terminal event of these particular simulation profiles.
- A stale, absent, or invalid propagation/correction never sends blind movement: the controller requests zero until the inputs are valid again. No mode here can address a physical UART or accepts ground-truth pose for control.
- The 2-km acceptance witness checks 79 fixed ordered checkpoints at 25 m spacing covering all nine regions. Path integrated from physical Gazebo poses, projected progress, ordered checkpoints, and final collision state are independently recorded. Pose quality and video-debug throughputs are separate, not a navigation substitute.
- RGB and native estimator tracking are archived as sampled original frames, with exact source timestamps. The optional third view is genuine RViz playback of this same archive, labelled REPLAY, with actual VIO body pose, camera record, and truth diagnostic trace only.
