# Reproducing the experiments

This guide describes which results can be reproduced from this checkout and which require external data or the Raspberry Pi environment.

## Numerical correction

The G105 experiment uses saved matrices from an initialization step. It compares the recorded ARM64 corrections with independent FP64 QR/SVD calculations.

```bash
python -m pip install -r docs/publications/2026-sqrtvins/requirements-reproduction.txt
python docs/publications/2026-sqrtvins/reproduce_first_step.py --output-dir reproduction-output
```

Run from the repository root. The original reproduction environment was Python 3.12 with NumPy 2.3.5. The script locates its evidence relative to its own file, verifies input hashes, and writes `reproduction-output/verification-first-step.json`. Preserve that report together with the repository commit and your Python/NumPy versions.

| Check | Saved result |
|---|---:|
| Matched original/QR input pairs | 10 / 10 |
| State dimension | 45 |
| Minimum eigenvalue of saved FP32 innovation matrix | −0.20148067 |
| Relative original increment error | 0.83076098 |
| Relative recorded QR increment error | 1.8581 × 10⁻⁸ |

The complete state norm contains quantities with different physical units. This result establishes a correction-step discrepancy. Full-estimator regression, trajectory accuracy and field navigation require their own evaluation. [Reproduction details](publications/2026-sqrtvins/reproduction-readme.md) · [Historical verification](publications/2026-sqrtvins/verification-first-step.json)

## Guide-tracking comparison

```bash
cd tests/results/2026-11-26-leader-135022/identity-v2
python compare.py
```

This command recomputes `comparison.json` from the committed observations and the two 600-frame timing replays. Back up a locally modified comparison file before running it. It requires NumPy. The comparison contains two distinct measurements:

- Full-recording output counts over 5,584 active-mode frames.
- Latency over a 600-frame paced replay with precomputed VIO poses.

For a complete detector/tracker rerun, obtain the source MCAP, rectified stereo calibration, Arm Runtime YOLO library and matching model, OSNet weights and the original Pi environment. The committed comparison script does not rerun inference. The recorded-data implementation and the ROS inference backend differ. [Experiment protocol](../tests/results/2026-11-26-leader-135022/identity-v2/README.md)

## Data and artifact availability

| Artifact | Availability in this repository |
|---|---|
| G105 inputs, source variants, hashes and numerical reproduction | Included under `docs/publications/2026-sqrtvins/` |
| Guide observations, coordinates and timing samples | Included under `tests/results/2026-11-26-leader-135022/` |
| 143-second readiness replay counters and VIO summary | Included under `tests/results/2026-11-26-field-readiness/` |
| Sensor calibration | Included under `data/calibration/d435i-947122071240/` |
| Estimator source changes and offline readers | Selected sources and patches under `tests/results/` and publication evidence |
| Complete patched estimator workspace from the Pi | External to this Git checkout |
| Full stereo/IMU MCAP recordings | External to this Git checkout |
| Compiled Arm Runtime library and full inference environment | External to this Git checkout |
| Generated MP4 demonstrations | Local artifacts, excluded from Git |
| Figure sources and presentation files | Included under `docs/architecture/` |

The original guide sequence was recorded on 26 November 2026 in `pi-d435i-135022-068351/stereo-imu`. The readiness test used a republished excerpt. The package directory named `d435i-947122071240` identifies the calibration provenance; verify sensor identity and optical configuration before reusing it.

The root README illustration is a recorded-data preview. The thin planned-path overlay in some older renders represents offline simulation. A start/end displacement is a loop-closure consistency measurement when return to the same point is known; it is not a ground-truth trajectory error.

## ROS 2 workspace

Use Ubuntu 24.04 and ROS 2 Jazzy. Package manifests declare ROS dependencies. In an environment with colcon and initialized rosdep:

```bash
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths ROS2/src --ignore-src -r -y
cd ROS2
colcon build --symlink-install --packages-up-to sirius_bringup sirius_motors sirius_perception
source install/setup.bash
```

The command builds the Sirius packages present in the checkout. Sensor and model setup instructions are maintained in the workspace documentation. The field recorder configuration and the older generic calibration directory are distinct saved profiles; use the profile explicitly named by the experiment you reproduce. [ROS 2 documentation](../ROS2/README.md) · [Recorded field estimator profile](../tests/results/2026-11-23-pi-field/195051-static-4s/estimator_config.yaml)

## Reporting a result

Record the commit, input sequence and interval, calibration hashes, initialization mode, compute platform, runtime backend, thread counts, and timing definition. State whether poses were precomputed and whether encoding was included. Report identity correctness separately from bounding-box availability. New outputs should use a separate directory so historical evidence remains traceable.
