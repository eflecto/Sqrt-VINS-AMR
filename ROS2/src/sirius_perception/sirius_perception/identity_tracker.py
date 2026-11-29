"""Appearance-verified single-person tracking, with a gallery anchored at acquisition."""
import cv2
import numpy as np
import onnxruntime as ort
from onnxruntime import InferenceSession

from .tracker import PersonTracker, overlap


class IdentityTracker(PersonTracker):
    def __init__(self, model_path, *, reid_model_path, **options):
        super().__init__(model_path, **options)
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.reid = InferenceSession(str(reid_model_path), sess_options=opts,
                                     providers=['CPUExecutionProvider'])
        self.input_name = self.reid.get_inputs()[0].name
        self.mean = np.array([.485, .456, .406], dtype=np.float32)
        self.std = np.array([.229, .224, .225], dtype=np.float32)

    def reset(self):
        super().reset()
        self.gallery = []
        self.pending = None
        self.votes = 0
        self.pending_ns = 0
        self.anchor_ns = 0
        self.last_reference_ns = 0

    def embedding(self, image, box):
        x, y, w, h = box
        crop = cv2.resize(image[y:y+h, x:x+w], (128, 256))
        crop = (crop.astype(np.float32) / 255. - self.mean) / self.std
        tensor = np.ascontiguousarray(crop.transpose(2, 0, 1)[None])
        v = self.reid.run(None, {self.input_name: tensor})[0].ravel()
        return v / max(np.linalg.norm(v), 1e-8)

    def set_box(self, small, box):
        self.box = box
        x, y, w, h = box
        reduced = (x//2, y//2, max(2, w//2), max(2, h//2))
        self.tracker = cv2.TrackerKCF_create()
        self.tracker.init(small, reduced)

    def lose(self):
        self.box = None
        self.tracker = None
        self.state = 'LOST'

    def update(self, rgb, stamp_ns, depth=None, depth_scale=.001):
        self.frame_count += 1
        scheduled = (self.frame_count - 1) % self.interval == 0
        small = cv2.resize(rgb, (rgb.shape[1]//2, rgb.shape[0]//2), interpolation=cv2.INTER_AREA)
        if self.state == 'SEARCHING':
            if not scheduled:
                return self.result('NONE')
            selected = self.selector.update(self.detect(rgb), depth, depth_scale, rgb.shape[1], stamp_ns)
            if selected is None:
                return self.result('NONE')
            self.target_id += 1
            self.state = 'TRACKING'
            self.set_box(small, selected['box'])
            self.gallery = [self.embedding(rgb, self.box)]
            self.anchor_ns = self.last_reference_ns = self.last_detection_ns = stamp_ns
            self.last_score = selected['confidence']
            self.acquisition_score = selected['score']
            self.acquisition_depth_m = selected['depth']
            self.acquisition_stable_seconds = selected['stable_seconds']
            return self.result('YOLO')
        if not scheduled:
            if self.state == 'TRACKING':
                ok, reduced = self.tracker.update(small)
                if ok:
                    x,y,w,h = [int(round(2*v)) for v in reduced]
                    x0,y0 = max(0,x),max(0,y)
                    x1,y1 = min(rgb.shape[1],x+w),min(rgb.shape[0],y+h)
                    if x1>x0 and y1>y0:
                        self.box = x0,y0,x1-x0,y1-y0
                        return self.result('KCF')
                self.lose()
            return self.result('NONE')

        candidates = [(b,p) for b,p in self.detect(rgb) if b[2]>=12 and b[3]>=38]
        if self.box is not None:
            candidates.sort(key=lambda item: overlap(item[0],self.box), reverse=True)
        ranked = []
        for box, confidence in candidates:
            vector = self.embedding(rgb, box)
            similarity = float(np.max(np.asarray(self.gallery) @ vector))
            continuous = self.box is not None and overlap(box,self.box)>=.24
            if continuous and similarity>=.72:
                if stamp_ns-self.anchor_ns<8e9 and stamp_ns-self.last_reference_ns>.6e9 and vector@self.gallery[0]>=.77:
                    self.gallery.append(vector)
                    self.last_reference_ns = stamp_ns
                self.last_detection_ns,self.last_score = stamp_ns,confidence
                self.set_box(small,box)
                return self.result('YOLO')
            ranked.append((similarity,box,confidence))

        self.lose()
        ranked.sort(key=lambda item:item[0],reverse=True)
        if not ranked or ranked[0][0]<.72 or (len(ranked)>1 and ranked[0][0]-ranked[1][0]<.065):
            self.pending,self.votes = None,0
            return self.result('NONE')
        _,box,confidence = ranked[0]
        consistent = self.pending is not None and overlap(self.pending,box)>.12 and stamp_ns-self.pending_ns<.9e9
        self.votes = self.votes+1 if consistent else 1
        self.pending,self.pending_ns = box,stamp_ns
        if self.votes<2:
            return self.result('NONE')
        self.pending,self.votes = None,0
        self.state = 'TRACKING'
        self.last_detection_ns,self.last_score = stamp_ns,confidence
        self.set_box(small,box)
        return self.result('REID')
