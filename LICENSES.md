# Attribution and license inventory

The repository combines project-owned ROS 2 packages, adapted estimator sources, models, scientific evidence and presentation assets. A single project-wide open-source license has not been assigned. Preserve the notices accompanying each component.

| Component | Existing notice / provenance |
|---|---|
| Sirius ROS 2 packages | Package manifests currently declare `Proprietary`. Public hosting does not add a broader license grant. |
| √VINS-derived estimator source and patches | The saved upstream license is LGPL-3.0. Preserve per-file copyright notices and the accompanying license text. |
| Publication reproduction bundle | Contains its own bundled GPL-3.0 and LGPL-related upstream license texts; consult the files below alongside the included source notices. |
| YOLO / OSNet models and inference runtimes | Their upstream model/runtime terms must be checked for the exact distribution used. The repository does not assign a replacement license to those artifacts. |
| Fonts, figures, manuscript templates and excerpts from related work | Retain the respective asset notices and source attribution. |

[Saved √VINS license](docs/publications/2026-sqrtvins/evidence/source/LICENSE-upstream) · [Publication bundle license directory](docs/publications/2026-sqrtvins/licenses/) · [ROS package manifests](ROS2/src/) · [Figure font assets](docs/architecture/figures/fonts/)

This inventory records existing notices. A future release should specify the distribution terms of the original Sirius code and audit the assets included in that release.
