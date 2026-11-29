"""Check selected VIO increments against bidirectional calibrated stereo-PnP."""
import json
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

K=np.array([[384.845703125,0.,315.533721924],[0.,384.845703125,242.486587524],[0.,0.,1.]])
BASELINE=.05033440515399
LEVER=np.array([-.00552000012249,.00510000018403,.0117399999872])
cv2.setNumThreads(2)
cv2.setRNGSeed(42)
sift=cv2.SIFT_create(nfeatures=2200,contrastThreshold=.008)


def triangulate(archive,stamp,min_disparity=1.75):
    def image(side):
        return cv2.imdecode(np.frombuffer(archive.read(f"{stamp}_{side}.png"),np.uint8),cv2.IMREAD_GRAYSCALE)
    left,right=image(0),image(1)
    # Use the surroundings above the lowest 20% of the view to reduce
    # contamination by a chassis or camera mount visible at the frame edge.
    mask=np.zeros_like(left);mask[5:384,5:635]=255
    points,desc=sift.detectAndCompute(left,mask)
    if len(points)<8:return None
    uv=np.array([p.pt for p in points],np.float32).reshape(-1,1,2)
    args=dict(winSize=(21,21),maxLevel=3,criteria=(3,24,.012))
    ir,sa,_=cv2.calcOpticalFlowPyrLK(left,right,uv,None,**args)
    back,sb,_=cv2.calcOpticalFlowPyrLK(right,left,ir,None,**args)
    uv=uv[:,0];ir=ir[:,0];back=back[:,0]
    d=uv[:,0]-ir[:,0]
    good=(sa.ravel()>0)&(sb.ravel()>0)&(np.linalg.norm(uv-back,axis=1)<.6)&(abs(uv[:,1]-ir[:,1])<.65)&(d>min_disparity)&(d<120)
    depth=(K[0,0]*BASELINE/d[good])[:,None]
    xyz=np.column_stack(((uv[good]-K[:2,2])/K[0,0]*depth,depth))
    return uv[good],desc[good],xyz


def rigid(xyz,uv):
    ok,r,t,ii=cv2.solvePnPRansac(xyz,uv,K,None,iterationsCount=500,reprojectionError=1.5,
                                   confidence=.999,flags=cv2.SOLVEPNP_EPNP)
    if not ok or ii is None or len(ii)<8:return None
    i=ii.ravel()
    r,t=cv2.solvePnPRefineLM(xyz[i],uv[i],K,None,r,t)
    T=np.eye(4);T[:3,:3]=cv2.Rodrigues(r)[0];T[:3,3]=t.ravel()
    uvpred=cv2.projectPoints(xyz,r,t,K,None)[0].reshape(-1,2)
    return T,np.linalg.norm(uvpred-uv,axis=1)


def fit(fa,fb):
    if fa is None or fb is None or min(len(fa[0]),len(fb[0]))<8:return {}
    a,da,xa=fa;b,db,xb=fb
    match=cv2.BFMatcher(cv2.NORM_L2)
    def matches(one,two):
        return {(m.queryIdx,m.trainIdx) for m,n in match.knnMatch(one,two,k=2) if m.distance<.74*n.distance}
    common=list(matches(da,db)&{(j,i) for i,j in matches(db,da)})
    if len(common)<8:return {}
    ia,ib=np.array(sorted(common)).T
    forward,back=rigid(xa[ia],b[ib]),rigid(xb[ib],a[ia])
    if forward is None or back is None:return {}
    tf,ef=forward;tb,eb=back
    good=(ef<1.5)&(eb<1.5)
    if int(good.sum())<6:return {}
    locations=a[ia[good]]
    distinct=len(np.unique(np.rint(locations/3),axis=0))
    cells=len(np.unique(np.floor(locations/[80,80]),axis=0))
    tf=np.linalg.inv(tf)
    translation=(tf[:3,3]+tb[:3,3])*.5
    difference=np.linalg.norm(tf[:3,3]-tb[:3,3])
    return dict(inliers=int(good.sum()),distinct_locations=distinct,image_cells=cells,
                reprojection_median_px=float(np.median(np.r_[ef[good],eb[good]])),
                reciprocal_translation_disagreement_m=float(difference),translation_cam_m=translation.tolist(),
                visual_distance_m=float(np.linalg.norm(translation)),
                visual_rotation_deg=float(np.rad2deg(Rotation.from_matrix(tf[:3,:3]).magnitude())),
                valid=bool(distinct>=18 and cells>=5 and difference<max(.10,.20*np.linalg.norm(translation))))


def quat(row):
    # sqrtVINS stores JPL global→IMU; scipy's Hamilton interpretation is IMU→global.
    return Rotation.from_quat([row['qx'],row['qy'],row['qz'],row['qw']])


def pos(row):
    return np.array([row['x'],row['y'],row['z']])+quat(row).apply(LEVER)


def main():
    state,source,output=map(Path,sys.argv[1:4])
    min_disparity=float(sys.argv[4]) if len(sys.argv)>4 else 1.75
    rows=np.genfromtxt(state,delimiter=',',names=True,invalid_raise=False)
    rows=rows[np.isfinite(rows['qw'])]
    stamps=rows['stamp_s']
    results=[]
    with zipfile.ZipFile(source) as archive:
        frames=json.loads(archive.read("frames.json"));windows=json.loads(archive.read("windows.json"))
        cache={}
        for case in windows:
            d=dict(reason=case["reason"],request=case["pair"],minimum_stereo_disparity_px=min_disparity)
            a,b=[frames[str(x)] for x in case["pair"]]
            if "error" in a or "error" in b:
                d["error"]="Missing original stereo frame";results.append(d);continue
            keys=[item["stamp"] for item in (a,b)]
            for key in keys:
                if key not in cache:cache[key]=triangulate(archive,key,min_disparity)
            d.update(fit(cache[keys[0]],cache[keys[1]]))
            t=np.array(keys,dtype=float)*1.e-9
            indexes=[np.argmin(abs(stamps-x)) for x in t]
            alignment=np.abs(stamps[indexes]-t)
            d.update(stamp_s=t.tolist(),pose_time_offset_s=alignment.tolist())
            if np.max(alignment)<.04:
                pa,pb=rows[indexes]
                ra,rb=quat(pa),quat(pb)
                delta=pos(pb)-pos(pa)
                d.update(vio_distance_m=float(np.linalg.norm(delta)),vio_dz_m=float(delta[2]),
                         vio_rotation_deg=float(np.rad2deg((ra.inv()*rb).magnitude())))
                if "translation_cam_m" in d:
                    dw=ra.apply(d["translation_cam_m"])
                    d.update(stereo_dz_via_vio_attitude_m=float(dw[2]),
                             delta_disagreement_m=float(np.linalg.norm(dw-delta)))
                if a["imu"]:
                    imu=np.array(a["imu"])[:,1:];acc=imu[:,:3];mean=np.mean(acc,axis=0)
                    direction=mean/np.linalg.norm(mean)
                    d.update(mean_accel_mss=float(np.linalg.norm(mean)),
                             accel_rms_residual_mss=float(np.sqrt(np.mean(np.sum((acc-mean)**2,axis=1)))),
                             mean_gyro_norm_rad_s=float(np.mean(np.linalg.norm(imu[:,3:],axis=1))),
                             gravity_tilt_deg=float(np.rad2deg(np.arccos(np.clip(ra.apply(direction)[2],-1,1)))))
                    if "translation_cam_m" in d:
                        d["stereo_dz_via_specific_force_m"]=float(np.dot(direction,d["translation_cam_m"]))
            results.append(d)
    output.write_text(json.dumps(results,indent=2))
    for row in results:
        print(row["reason"], *(row.get(x) for x in ("valid","distinct_locations","vio_distance_m","visual_distance_m","vio_dz_m","stereo_dz_via_specific_force_m","gravity_tilt_deg")))


if __name__=="__main__":
    main()
