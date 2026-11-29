<div align="center">

# √VINS++ · Sqrt-VINS-AMR

**Square-root visual–inertial estimation and person-path reconstruction on ARM64**

Raspberry Pi 5 · RealSense D435i · ROS 2 Jazzy

[Method](#method) · [Experiments](#experiments) · [Reproduction](#reproduction) · [ROS 2](ROS2/README.md) · [Research artifacts](docs/publications/2026-sqrtvins/revision-3/README.md)

</div>

<p align="center">
  <img src="tests/results/2026-11-26-field-readiness/sample.jpg" width="720" alt="Recorded D435i image with a tracked person and reconstructed camera and guide trajectories">
</p>
<p align="center"><em>Offline replay on Raspberry Pi 5 with stereo guide localization and a precomputed camera trajectory.</em></p>

Sqrt-VINS-AMR is a research workspace for visual–inertial estimation and person-path reconstruction on a resource-constrained ground robot. It combines a numerical investigation of √VINS initialization with D435i stereo/IMU processing, automatic guide acquisition, identity-aware tracking, and ROS 2 integration.

The estimator is derived from RPNG √VINS. The repository contains ROS 2 packages, calibration profiles, selected estimator sources and patches, reproduction scripts, and research artifacts. Full robot path following remains under integration. [Upstream √VINS](https://github.com/rpng/sqrtVINS) · [Deployment status](docs/decisions/2026-11-27-pi-field-inventory.md)

## Method

**Numerically stable correction.** In the audited initialization step, explicitly forming the innovation matrix in FP32 produced a negative minimum eigenvalue. We evaluate an equivalent augmented least-squares solve using QR in FP64:

$$
P=U^\top U,\qquad A=HU^\top,\qquad S=I+AA^\top,
$$

$$
y^\star=\underset{y}{\operatorname{argmin}}\;
\left\|\begin{bmatrix}A\\I\end{bmatrix}y-
\begin{bmatrix}r\\0\end{bmatrix}\right\|_2^2,
\qquad \delta x=U^\top y^\star.
$$

Here, $P$ is the prior covariance, $U$ its upper-triangular factor, $H$ the compressed normalized Jacobian, $r$ the normalized residual, and $\delta x$ the state increment. The numerical result concerns this linear step; full-estimator regression is documented separately. [Source changes and reproduction](docs/publications/2026-sqrtvins/reproduction-readme.md)

**Guide-path reconstruction.** YOLO detections, KCF tracking and appearance-based reassociation produce guide observations. Stereo depth provides metric positions in the camera frame. Camera poses transform successive observations into a common local frame, where filtering and waypoint selection yield the observed guide path. The replay uses Arm Runtime for YOLO and ONNX Runtime for OSNet; the ROS node currently uses ONNX Runtime for detector inference. [Implementation and timing protocol](tests/results/2026-11-26-leader-135022/identity-v2/README.md)

```mermaid
flowchart LR
    IR["Stereo IR + calibration"] --> VIO["√VINS camera poses"]
    IMU["IMU"] --> VIO
    IR --> TRACK["Guide detection and tracking"]
    IR --> DEPTH["Stereo depth"]
    TRACK --> POS["Guide position in camera frame"]
    DEPTH --> POS
    VIO --> WORLD["Transform at observation time"]
    POS --> WORLD
    WORLD --> PATH["Filtered guide waypoints"]
```

This graph describes the recorded-data pipeline. Semantic masking of people in VIO belongs to the proposed architecture and has not been validated as an integrated system in these experiments. [Architecture proposal](docs/architecture/figures/sirius-sqrtvins-path.tex)

## Experiments

### Numerical correction · G105

The original and modified steps use matched saved inputs. The relative increment error is measured against an independent FP64 QR reference, $\varepsilon_\delta=\|\delta x-\delta x_{\mathrm{ref}}\|_2/\|\delta x_{\mathrm{ref}}\|_2$.

| Quantity | Original FP32 step | QR / FP64 step |
|---|---:|---:|
| Relative full-state increment error | $8.3076\times10^{-1}$ | $1.8581\times10^{-8}$ |

The saved FP32 innovation matrix has $\lambda_{\min}(S)=-0.20148$; recomputation from its factors in FP64 gives approximately 1. The QR step avoids forming $S$. The full-state norm combines quantities with different units and does not express position error in metres. [Inputs, hashes and verification](docs/publications/2026-sqrtvins/verification-first-step.json)

### Guide tracking · recorded D435i sequence

Both variants process 5,584 active-mode frames from the same sequence on Pi 5. The timed replay uses a separate 600-frame interval with precomputed VIO poses.

| Quantity | Baseline | Identity-aware variant |
|---|---:|---:|
| Frames with a reported bounding box | 1,669 / 5,584 | 4,087 / 5,584 |
| Frames with metric guide coordinates | 1,643 | 4,060 |
| Processing time, mean | 55.18 ms | 44.65 ms |
| Paced-replay latency, p95 | 2,331.07 ms | 99.53 ms |

Bounding-box coverage measures output availability. Identity correctness was manually inspected on 25 sampled frames; tuning and evaluation used the same recording. Timing excludes online VIO computation and video encoding. [Protocol and limitations](tests/results/2026-11-26-leader-135022/identity-v2/README.md) · [Machine-readable comparison](tests/results/2026-11-26-leader-135022/identity-v2/comparison.json)

### Stereo/IMU recording · pipeline readiness

A 143-second archive excerpt was republished and recorded on Pi 5. The closed MCAP contained 4,205 complete stereo pairs and 28,596 IMU messages. Static initialization succeeded with a 4.035-second window, followed by 4,082 pose outputs. Separate CRSF/virtual-UART checks verified recording continuity during motor-port loss and clean closure from CH7. This experiment used replayed sensor input. [VIO results](tests/results/2026-11-26-field-readiness/metrics.json) · [Switch and hotplug checks](tests/results/2026-11-26-field-readiness/gx12/run.log)

## Reproduction

The numerical experiment can be reproduced from a fresh clone without robot hardware:

```bash
git clone https://github.com/eflecto/Sqrt-VINS-AMR.git
cd Sqrt-VINS-AMR
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r docs/publications/2026-sqrtvins/requirements-reproduction.txt
python docs/publications/2026-sqrtvins/reproduce_first_step.py --output-dir reproduction-output
```

The script verifies the stored input hashes and writes a new verification report. Data requirements, configuration selection and full replay dependencies are documented in the reproduction guide. [Reproduction guide](docs/reproducibility.md)

## ROS 2 and hardware

The target platform is Pi 5 with Ubuntu 24.04, ROS 2 Jazzy and D435i. The field profile records rectified IR stereo at 640 × 480 / 30 Hz and combined IMU at 200 Hz.

| Component | Entry point |
|---|---|
| Sensor integration and CRSF reception | [ROS 2 workspace](ROS2/README.md) |
| Manual drive and UART reconnection | [Motor node](ROS2/src/sirius_motors/README.md) |
| Acquisition, tracking and reassociation | [Perception package](ROS2/src/sirius_perception) |
| Laptop / Android ground station | [Ground station](ground_station/README.md) |
| Boot recording, CH7 and CH8 | [Field controls](docs/decisions/2026-11-26-gx12-field-switches.md) |
| Saved sensor-specific calibration | [D435i calibration](data/calibration/d435i-947122071240) |

The three field services start RC reception, manual motor control and stereo/IMU recording. The estimator and guide tracker are launched separately. Autonomous route execution and obstacle avoidance remain under integration. [Audited deployment](docs/decisions/2026-11-27-pi-field-inventory.md)

## Repository organization

| Path | Contents |
|---|---|
| `ROS2/` | ROS 2 packages, launch files and service definitions |
| `scripts/` | Recording, replay and analysis entry points |
| `data/calibration/` | Sensor calibration and estimator configuration |
| `tests/results/` | Reports, selected inputs, outputs and replay scripts |
| `docs/architecture/` | Diagrams, figure sources and presentations |
| `docs/publications/` | Manuscripts and numerical evidence |
| `docs/decisions/` | Engineering decisions and deployment records |
| `research/` | Related implementations and publications |
| `ground_station/` | Ground-station application |
| `hardware/`, `firmware/`, `STL/` | Hardware notes and reserved firmware/CAD locations |

Large sensor recordings and generated videos are excluded from Git. Selected evidence and still frames are included; full replay depends on external datasets and runtimes. [Data and artifact availability](docs/reproducibility.md#data-and-artifact-availability)

## Publications and citation

Associated manuscripts are research drafts; publication acceptance and a DOI for this project have not been recorded. Cite the software with the exact commit used in an experiment. [Citation metadata](CITATION.cff) · [Current manuscripts](docs/publications/2026-sqrtvins/revision-3/README.md)

The upstream estimator is described by Y. Peng, C. Chen, K. Wu and G. Huang, *sqrtVINS: Robust and Ultrafast Square-Root Filter-based 3D Motion Tracking*, 2025. [Paper](https://arxiv.org/abs/2510.10346) · [Author implementation](https://github.com/rpng/sqrtVINS)

The application context includes M. Antonucci et al., *Humans as path-finders for mobile robots using teach-by-showing navigation*, 2023. [Related-work review](research/papers/teach-by-showing-2026-11-19.md)

## Attribution and licensing

Upstream source notices and bundled asset terms apply to their respective files. The Sirius ROS package manifests currently declare `Proprietary`; this repository has no project-wide open-source license grant. [Attribution and license inventory](LICENSES.md)

**Maintainer** · Vladislav Rukavishnikov · [eflecto](https://github.com/eflecto)

[Project context](PROJECT_CONTEXT.md) · [Agent instructions](AGENTS.md)
