"""Automatic target selection and short-term image tracking."""

import cv2
import numpy as np
import onnxruntime as ort

from .selection import CandidateSelector


def overlap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    intersection = max(0, min(ax + aw, bx + bw) - max(ax, bx)) * max(
        0, min(ay + ah, by + bh) - max(ay, by)
    )
    union = aw * ah + bw * bh - intersection
    return intersection / union if union > 0 else 0.0


class PersonTracker:
    def __init__(self, model_path, detection_interval=5, confirmation_count=3,
                 score_threshold=0.5, threads=2, stable_time=1.0,
                 selection_options=None):
        if detection_interval < 1 or confirmation_count < 1:
            raise ValueError('detection_interval and confirmation_count must be positive')
        if not 0 < score_threshold < 1 or threads < 1 or stable_time <= 0:
            raise ValueError('invalid tracking parameters')
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            model_path, sess_options=options, providers=['CPUExecutionProvider']
        )
        self.interval = detection_interval
        self.confirmation_count = confirmation_count
        self.selector = CandidateSelector(
            stable_time=stable_time, min_observations=confirmation_count,
            **(selection_options or {})
        )
        self.threshold = score_threshold
        self.target_id = 0
        self.reset()

    def reset(self):
        self.state = 'SEARCHING'
        self.tracker = None
        self.box = None
        self.selector.reset()
        self.frame_count = 0
        self.last_score = 0.0
        self.last_detection_ns = 0
        self.acquisition_score = 0.0
        self.acquisition_depth_m = 0.0
        self.acquisition_stable_seconds = 0.0

    def detect(self, rgb):
        height, width = rgb.shape[:2]
        image = cv2.resize(rgb, (640, 640))
        tensor = np.ascontiguousarray(image.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        logits, boxes = self.session.run(['logits', 'pred_boxes'], {'pixel_values': tensor})
        scores = 1.0 / (1.0 + np.exp(-np.clip(logits[0, :, 0], -45, 45)))
        indexes = np.flatnonzero((scores >= self.threshold) & (logits[0].argmax(axis=1) == 0))
        detections = []
        for index in indexes:
            cx, cy, bw, bh = boxes[0, index]
            x1 = max(0, min(width - 1, int((cx - bw / 2) * width)))
            y1 = max(0, min(height - 1, int((cy - bh / 2) * height)))
            x2 = max(0, min(width, int((cx + bw / 2) * width)))
            y2 = max(0, min(height, int((cy + bh / 2) * height)))
            if x2 > x1 and y2 > y1:
                detections.append(((x1, y1, x2 - x1, y2 - y1), float(scores[index])))
        return detections

    def update(self, rgb, stamp_ns, depth=None, depth_scale=0.001):
        self.frame_count += 1
        if self.state == 'LOST':
            return self.result('NONE')
        source = 'NONE'
        if self.state == 'TRACKING':
            ok, box = self.tracker.update(rgb)
            if not ok:
                self.state = 'LOST'
                self.box = None
                return self.result('NONE')
            self.box = tuple(int(v) for v in box)
            source = 'KCF'
        if self.frame_count % self.interval == 1 or self.interval == 1:
            detections = self.detect(rgb)
            if self.state == 'SEARCHING':
                if depth is not None and depth.shape != rgb.shape[:2]:
                    depth = None
                selected = self.selector.update(detections, depth, depth_scale, rgb.shape[1], stamp_ns)
                if selected is not None:
                    self.target_id += 1
                    self.state = 'TRACKING'
                    self.box = selected['box']
                    self.acquisition_score = selected['score']
                    self.acquisition_depth_m = selected['depth']
                    self.acquisition_stable_seconds = selected['stable_seconds']
                    self.tracker = cv2.TrackerKCF_create()
                    self.tracker.init(rgb, self.box)
                    self.last_score = selected['confidence']
                    self.last_detection_ns = stamp_ns
                    source = 'YOLO'
            else:
                matched = [(box, score) for box, score in detections if overlap(self.box, box) >= 0.3]
                if not matched:
                    self.state = 'LOST'
                    self.box = None
                    return self.result('NONE')
                self.box, self.last_score = max(matched, key=lambda item: overlap(self.box, item[0]))
                self.tracker = cv2.TrackerKCF_create()
                self.tracker.init(rgb, self.box)
                self.last_detection_ns = stamp_ns
                source = 'YOLO'
        return self.result(source)

    def result(self, source):
        return {
            'state': self.state, 'source': source, 'box': self.box,
            'target_id': self.target_id, 'score': self.last_score,
            'last_detection_ns': self.last_detection_ns,
            'acquisition_score': self.acquisition_score,
            'acquisition_depth_m': self.acquisition_depth_m,
            'acquisition_stable_seconds': self.acquisition_stable_seconds,
        }
