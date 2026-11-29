import unittest

import numpy as np

from sirius_perception.selection import CandidateSelector, depth_median


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.depth = np.full((200, 400), 4000, dtype=np.uint16)
        self.center = (165, 40, 50, 120)
        self.side = (290, 40, 50, 120)
        self.selector = CandidateSelector()

    def update(self, t, detections, depth=None):
        image = self.depth if depth is None else depth
        return self.selector.update(detections, image, 0.001, 400, int(t * 1e9))

    def test_waits_and_selects_stable_center(self):
        detections = [(self.center, 0.8), (self.side, 0.9)]
        self.assertIsNone(self.update(1.0, detections))
        self.assertIsNone(self.update(1.5, detections))
        chosen = self.update(2.0, detections)
        self.assertEqual(chosen['box'], self.center)

    def test_distance_affects_ranking(self):
        self.selector.minimum_margin = 0.0
        self.depth[:, 100:200] = 7000
        self.depth[:, 250:350] = 500
        detections = [(self.center, 0.9), (self.side, 0.9)]
        for t in (1.0, 1.5, 2.0):
            selected = self.update(t, detections)
        self.assertEqual(selected['box'], self.side)

    def test_missing_depth_never_locks(self):
        self.depth.fill(0)
        for t in (1.0, 1.5, 2.0, 2.5):
            self.assertIsNone(self.update(t, [(self.center, 0.9)]))

    def test_time_reversal_restarts_evidence(self):
        detections = [(self.center, 0.9)]
        self.update(1.0, detections)
        self.update(1.5, detections)
        self.assertIsNone(self.update(1.2, detections))
        self.assertIsNone(self.update(1.7, detections))
        self.assertIsNotNone(self.update(2.2, detections))

    def test_ambiguous_competitors_wait(self):
        a, b = (130, 40, 40, 120), (230, 40, 40, 120)
        detections = [(a, 0.9), (b, 0.9)]
        for t in (1.0, 1.5, 2.0, 2.5):
            self.assertIsNone(self.update(t, detections))

    def test_depth_filters_invalid_values(self):
        depth = np.zeros((200, 400), dtype=np.uint16)
        depth[70:100, 180:200] = 1800
        self.assertAlmostEqual(depth_median(depth, self.center, 0.001), 1.8, places=5)
        depth.fill(0)
        self.assertIsNone(depth_median(depth, self.center, 0.001))

    def test_movement_restarts_wait(self):
        box1 = (140, 40, 80, 120)
        box2 = (165, 40, 80, 120)
        self.update(1.0, [(box1, 0.9)])
        self.assertIsNone(self.update(1.2, [(box2, 0.9)]))
        self.assertIsNone(self.update(1.7, [(box2, 0.9)]))
        self.assertIsNotNone(self.update(2.2, [(box2, 0.9)]))


if __name__ == '__main__':
    unittest.main()
