"""Causal sparse stereo odometry for the rectified 640×480 IR pair of D435i #947122071240."""
from dataclasses import dataclass
import time

import cv2
import numpy as np


@dataclass(frozen=True)
class Estimate:
    stamp: float
    segment: int
    status: str
    pose: object
    inliers: int
    tracked: int
    reprojection_px: float
    keyframe: bool
    compute_ms: float


class StereoOdometry:
    def __init__(self, features=430, threads=2):
        cv2.setNumThreads(threads)
        cv2.setRNGSeed(42)
        self.features = features
        self.fx = self.fy = 384.845703125
        self.cx, self.cy = 315.533721924, 242.486587524
        self.baseline = 0.05033440515399
        self.K = np.array([[self.fx,0,self.cx],[0,self.fy,self.cy],[0,0,1]], np.float64)
        self.flow = dict(winSize=(17,17), maxLevel=3,
                         criteria=(cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS,18,.02))
        self.last_stamp = None
        self.last_valid = None
        self.segment = -1
        self.xyz = None

    def _track(self, old, new, previous):
        original = np.ascontiguousarray(previous.reshape(-1,1,2), np.float32)
        current, ok_f, _ = cv2.calcOpticalFlowPyrLK(old,new,original,None,**self.flow)
        back, ok_b, _ = cv2.calcOpticalFlowPyrLK(new,old,current,None,**self.flow)
        p = current.reshape(-1,2)
        keep = ok_f.ravel().astype(bool) & ok_b.ravel().astype(bool)
        keep &= np.linalg.norm(back.reshape(-1,2)-previous.reshape(-1,2),axis=1) < .85
        keep &= (p[:,0]>=4)&(p[:,0]<636)&(p[:,1]>=4)&(p[:,1]<476)
        return p, keep

    def _stereo_points(self,left,right,count):
        pts=cv2.goodFeaturesToTrack(left, count, .006, 7.5, blockSize=5)
        if pts is None or len(pts)<15:
            return None
        uv=pts.reshape(-1,2)
        other,ok=self._track(left,right,uv)
        disparity=uv[:,0]-other[:,0]
        ok &= (abs(uv[:,1]-other[:,1])<.8)&(disparity>1.65)&(disparity<125.)
        if ok.sum()<15:
            return None
        uv=uv[ok]
        depth=(self.fx*self.baseline/disparity[ok])[:,None]
        return uv,np.column_stack(((uv-np.array([self.cx,self.cy]))/
                                   np.array([self.fx,self.fy])*depth,depth))

    def _make_anchor(self, left, right, pose, stamp, points=None):
        points=self._stereo_points(left,right,self.features) if points is None else points
        if points is None:
            return False
        uv,self.xyz=points
        self.uv=uv.copy()
        self.anchor_uv=uv.copy()
        self.prev=left
        self.anchor_pose=pose.copy()
        self.anchor_stamp=stamp
        self.anchor_count=len(uv)
        return True

    def _pnp(self,xyz,uv):
        if len(xyz)<9:
            return None
        ok,r,t,accepted=cv2.solvePnPRansac(xyz,uv,self.K,None,iterationsCount=100,
                                          reprojectionError=1.65,confidence=.995,
                                          flags=cv2.SOLVEPNP_EPNP)
        if not ok or accepted is None:
            return None
        ii=accepted.ravel()
        if len(ii)<9 or len(ii)<.28*len(xyz) or min(np.ptp(uv[ii],axis=0))<35:
            return None
        r,t=cv2.solvePnPRefineLM(xyz[ii],uv[ii],self.K,None,r,t)
        error=np.linalg.norm(cv2.projectPoints(xyz[ii],r,t,self.K,None)[0].reshape(-1,2)-uv[ii],axis=1)
        T=np.eye(4)
        T[:3,:3],T[:3,3]=cv2.Rodrigues(r)[0],t.ravel()
        return T,ii,float(np.median(error))

    def step(self, stamp, left, right):
        started=time.perf_counter()
        if left.shape!=(480,640) or right.shape!=(480,640) or left.dtype!=np.uint8 or right.dtype!=np.uint8:
            raise ValueError("Expected two rectified 640x480 mono8 images")
        def result(status,pose=None,n=0,tracked=0,err=np.nan,keyframe=False):
            return Estimate(stamp,self.segment,status,pose,n,tracked,err,keyframe,
                            1000*(time.perf_counter()-started))
        if self.last_stamp is not None and stamp<=self.last_stamp:
            return result("nonincreasing_stamp")
        self.last_stamp=stamp
        if self.xyz is None:
            pose=np.eye(4)
            if not self._make_anchor(left,right,pose,stamp):
                return result("waiting_for_stereo")
            self.segment+=1
            self.last_valid=stamp
            self.previous_pose=pose.copy()
            return result("origin",pose,tracked=self.anchor_count,keyframe=True)

        current, keep=self._track(self.prev,left,self.uv)
        n=int(keep.sum())
        xyz=self.xyz[keep]
        uv=current[keep]
        anchor_uv=self.anchor_uv[keep]
        solution=self._pnp(xyz,uv)
        if solution is None:
            # In a turn the points in the previous view may leave the field of
            # view. Use depth on new points in the current stereo pair.
            reverse_points=self._stereo_points(left,right,max(self.features,650))
            if reverse_points is not None:
                cur_uv,cur_xyz=reverse_points
                old_uv,good=self._track(left,self.prev,cur_uv)
                backward=self._pnp(cur_xyz[good],old_uv[good])
                if backward is not None:
                    prev_T_current,indices,err=backward
                    pose=self.previous_pose@prev_T_current
                    self._make_anchor(left,right,pose,stamp,reverse_points)
                    self.last_valid,self.previous_pose=stamp,pose.copy()
                    return result("reverse_pnp",pose,len(indices),int(good.sum()),err,True)
            if stamp-self.last_valid>.45:
                # The transform across this gap is unknown. Restart in a distinct frame.
                self.xyz=None
                return result("segment_lost",tracked=n)
            return result("no_pose",tracked=n)
        c_T_a,ii,err=solution
        pose=self.anchor_pose@np.linalg.inv(c_T_a)
        self.last_valid=stamp
        self.previous_pose=pose.copy()
        shift=float(np.median(np.linalg.norm(uv[ii]-anchor_uv[ii],axis=1)))
        change=(len(ii)<max(55,.48*self.anchor_count) or shift>32 or
                (stamp-self.anchor_stamp>4 and len(ii)<.7*self.anchor_count))
        keyframe=change and self._make_anchor(left,right,pose,stamp)
        if not keyframe:
            self.xyz,self.uv,self.anchor_uv,self.prev=xyz[ii],uv[ii],anchor_uv[ii],left
        return result("tracked",pose,len(ii),n,err,keyframe)
