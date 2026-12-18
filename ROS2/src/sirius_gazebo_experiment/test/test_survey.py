import math
import sys
import unittest
import cv2
import numpy as np
from sirius_gazebo_experiment.survey import BoundedAid, T_BODY_LEFT, landmark_map, pnp_observation, survey_from_camera, wrap

class TestSurvey(unittest.TestCase):
    def test_distribution_default_detector_calls(self):
        d=cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
        marker=cv2.aruco.generateImageMarker(d,3,256) if hasattr(cv2.aruco,"generateImageMarker") else cv2.aruco.drawMarker(d,3,256)
        image=np.pad(marker,32,constant_values=255)
        if hasattr(cv2.aruco,"detectMarkers"):
            corners,ids,_=cv2.aruco.detectMarkers(image,d)
        else:
            corners,ids,_=cv2.aruco.ArucoDetector(d).detectMarkers(image)
        self.assertEqual(ids.flatten().tolist(),[3])
        self.assertEqual(corners[0].shape,(1,4,2))

    def test_pose_with_nonzero_yaw_and_base_optical_lever_arm(self):
        h=math.radians(14.5)
        c,s=math.cos(h),math.sin(h)
        B=np.array([[c,-s,0.,2.0],[s,c,0.,.29],[0.,0.,1.,.015],[0.,0.,0.,1.]])
        C=np.linalg.inv(B@T_BODY_LEFT)
        np.testing.assert_allclose(survey_from_camera(C[:3,:3],C[:3,3]),B,atol=1e-10)
        known=landmark_map()
        ids=[0,1,2,3];K=np.array([[430.,0.,320.],[0.,430.,240.],[0.,0.,1.]])
        D=np.zeros(5);r=cv2.Rodrigues(C[:3,:3])[0]
        pixels=[cv2.projectPoints(known[i],r,C[:3,3],K,D)[0].reshape(4,2) for i in ids]
        result,status=pnp_observation(known,ids,pixels,K,D)
        self.assertEqual(status,"ok")
        self.assertAlmostEqual(result["x_m"],2.,places=4)
        self.assertAlmostEqual(result["y_m"],.29,places=4)
        self.assertAlmostEqual(result["yaw_rad"],h,places=4)
        self.assertIsNone(pnp_observation(known,[0],pixels[:1],K,D)[0])

    def test_innovation_gate_bounded_rate_and_fallback(self):
        a=BoundedAid()
        p=dict(x_m=.65,y_m=-.22,yaw_rad=math.radians(4.))
        self.assertEqual(a.candidate(1.,(0.,0.,0.),p),"waiting_two_observations")
        self.assertEqual(a.candidate(1.2,(0.,0.,0.),p),"accepted")
        a.tick(1.2);prev=np.zeros(3)
        for j in range(1,147):
            t=1.2+j*.05;c,fresh=a.tick(t)
            self.assertLessEqual(np.linalg.norm((c-prev)[:2]),.0120001)
            self.assertLessEqual(abs(c[2]-prev[2]),math.radians(.090001))
            prev=c
        self.assertFalse(fresh)
        np.testing.assert_allclose(c,np.zeros(3),atol=1e-7)
        self.assertEqual(a.candidate(9.,(0.,0.,0.),dict(x_m=8.,y_m=0.,yaw_rad=0.)),"innovation_or_nan")
        self.assertEqual(a.candidate(9.,(0.,0.,0.),dict(x_m=float("nan"),y_m=0.,yaw_rad=0.)),"innovation_or_nan")

if __name__=="__main__":unittest.main()
