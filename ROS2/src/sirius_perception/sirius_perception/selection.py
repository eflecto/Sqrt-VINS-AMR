"""Rank stable person candidates using position, RGB-aligned depth and time."""

import math

import numpy as np


def box_iou(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    area = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(
        0, min(ay + ah, by + bh) - max(ay, by)
    )
    union = aw * ah + bw * bh - area
    return area / union if union > 0 else 0.0


def depth_median(depth, box, scale):
    """Estimate depth from a central torso patch, excluding invalid pixels."""
    x, y, w, h = box
    patch = depth[int(y + 0.25 * h):int(y + 0.65 * h),
                  int(x + 0.30 * w):int(x + 0.70 * w)]
    if patch.size == 0:
        return None
    values = patch.astype(np.float32) * scale
    valid = values[np.isfinite(values) & (values >= 0.3) & (values <= 8.0)]
    if valid.size < max(20, int(patch.size * 0.2)):
        return None
    return float(np.median(valid))


class CandidateSelector:
    def __init__(self, center_scale=0.35, distance_scale=2.0,
                 stable_time=1.0, min_observations=3, max_gap=1.0,
                 max_center_speed=0.15, max_depth_speed=0.5,
                 minimum_margin=0.08, center_weight=0.4,
                 distance_weight=0.35, time_weight=0.25):
        if (center_scale <= 0 or distance_scale <= 0 or stable_time <= 0
                or min_observations < 1 or max_gap <= 0
                or max_center_speed <= 0 or max_depth_speed <= 0
                or minimum_margin < 0 or min(center_weight, distance_weight, time_weight) < 0):
            raise ValueError('Invalid candidate selection parameters')
        if not math.isclose(center_weight + distance_weight + time_weight, 1.0, abs_tol=1e-6):
            raise ValueError('Candidate weights must sum to one')
        self.center_scale = center_scale
        self.distance_scale = distance_scale
        self.stable_time = stable_time
        self.min_observations = min_observations
        self.max_gap = max_gap
        self.max_center_speed = max_center_speed
        self.max_depth_speed = max_depth_speed
        self.minimum_margin = minimum_margin
        self.center_weight = center_weight
        self.distance_weight = distance_weight
        self.time_weight = time_weight
        self.candidates = []
        self.last_stamp = None

    def reset(self):
        self.candidates = []
        self.last_stamp = None

    def update(self, detections, depth, scale, width, stamp_ns):
        if depth is None or depth.shape[1] != width:
            self.reset()
            return None
        t = stamp_ns * 1e-9
        if self.last_stamp is not None and t <= self.last_stamp:
            self.reset()
        self.last_stamp = t
        observations = []
        for box, confidence in detections:
            z = depth_median(depth, box, scale)
            if z is not None:
                observations.append((box, confidence, z))
        previous = [c for c in self.candidates if 0 < t - c['last'] <= self.max_gap]
        pairs = []
        for i, candidate in enumerate(previous):
            for j, (box, _, _) in enumerate(observations):
                iou = box_iou(candidate['box'], box)
                if iou >= 0.3:
                    pairs.append((iou, i, j))
        matches = {}
        used_previous = set()
        for _, i, j in sorted(pairs, reverse=True):
            if i not in used_previous and j not in matches:
                matches[j] = previous[i]
                used_previous.add(i)
        current = []
        for j, (box, confidence, z) in enumerate(observations):
            center = (box[0] + box[2] / 2) / width
            center_y = (box[1] + box[3] / 2) / depth.shape[0]
            candidate = matches.get(j)
            if candidate is None:
                candidate = {'first': t, 'count': 0}
            else:
                dt = t - candidate['last']
                center_speed = math.hypot(
                    center - candidate['center'], center_y - candidate['center_y']
                ) / dt
                depth_speed = abs(z - candidate['depth']) / dt
                if center_speed > self.max_center_speed or depth_speed > self.max_depth_speed:
                    candidate['first'] = t
                    candidate['count'] = 0
            candidate.update(box=box, confidence=confidence, depth=z,
                             center=center, center_y=center_y,
                             last=t, count=candidate['count'] + 1)
            current.append(candidate)
        self.candidates = current
        scored = []
        for candidate in current:
            elapsed = t - candidate['first']
            if elapsed < self.stable_time or candidate['count'] < self.min_observations:
                continue
            center_score = math.exp(-abs(candidate['center'] - 0.5) / self.center_scale)
            distance_score = math.exp(-candidate['depth'] / self.distance_scale)
            time_score = min(elapsed / (2 * self.stable_time), 1.0)
            score = (self.center_weight * center_score + self.distance_weight * distance_score
                     + self.time_weight * time_score)
            candidate['score'] = score
            candidate['stable_seconds'] = elapsed
            scored.append((score, candidate))
        scored.sort(key=lambda value: value[0], reverse=True)
        if not scored:
            return None
        if len(scored) > 1 and scored[0][0] - scored[1][0] < self.minimum_margin:
            return None
        return scored[0][1]
