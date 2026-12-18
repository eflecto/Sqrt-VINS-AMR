"""Surveyed Gazebo tag assets and camera-only PnP. No truth interfaces."""
from pathlib import Path
import json
import math
from xml.etree import ElementTree as ET
import numpy as np

# Survey origin uses the configured spawn convention, not simulated odometry.
# Calibration convention: optical camera coordinates in the body / IMU frame.
T_BODY_LEFT=np.array([[0.,0.,1.,.21],[-1.,0.,0.,.0475],[0.,-1.,0.,.19],[0.,0.,0.,1.]])
SURVEY_ZERO_W=np.array([0.,.08,.08])
TAG_SIDE=.64
DICT_NAME="DICT_APRILTAG_36h11"


def yaw(R):
    return math.atan2(R[1,0],R[0,0])


def wrap(x):
    return math.atan2(math.sin(x),math.cos(x))


def tag_spec():
    ans=[]
    for index,x in enumerate(np.arange(6.5,161.,8.25)):
        for side in (-1,1):
            angle=side*.17
            right=np.array([math.sin(angle),-math.cos(angle),0.])
            up=np.array([0.,0.,1.])
            front=np.cross(right,up)
            p=np.array([x+(0.42 if side>0 else 0.),side*1.78,.64+(0.10 if side>0 else 0.)])
            tag_id=2*index+int(side>0)
            ans.append((tag_id,p,right,up,front))
    return ans


def corners(center,right,up,side_length=TAG_SIDE):
    return np.array([center+side_length*(i*right+j*up)/2 for (i,j) in ((-1,1),(1,1),(1,-1),(-1,-1))])


def landmark_map():
    return {i: corners(p-SURVEY_ZERO_W,r,u) for i,p,r,u,n in tag_spec()}


def cell(parent,tag,value):
    e=ET.SubElement(parent,tag);e.text=str(value);return e


def install_survey(world_file):
    import cv2
    root=Path(world_file).parent
    output=root/"surveyed_tag_assets";output.mkdir()
    tree=ET.parse(world_file)
    world=tree.find("world")
    dictionary=cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco,DICT_NAME))
    manifest={}
    for i,p,right,up,front in tag_spec():
        img=cv2.aruco.generateImageMarker(dictionary,i,256) if hasattr(cv2.aruco,"generateImageMarker") else cv2.aruco.drawMarker(dictionary,i,256)
        # One quiet-zone module outside the detected edge. Corner-to-corner
        # physical size remains TAG_SIDE, excluding this white margin.
        img=np.pad(img,32,constant_values=255)
        pic=output/f"survey_{i}.png"
        if not cv2.imwrite(str(pic),img): raise IOError(pic)
        shape=corners(p,right,up,TAG_SIDE*1.25)
        obj=output/f"survey_{i}.obj";mtl=output/f"survey_{i}.mtl"
        mtl.write_text(f"newmtl survey_tex\nKd 1 1 1\nKa 1 1 1\nmap_Kd {pic.name}\n")
        obj.write_text("mtllib "+mtl.name+"\no front\n"+"\n".join("v %.7f %.7f %.7f"%tuple(a-p) for a in shape)+
             "\nvt 0 1\nvt 1 1\nvt 1 0\nvt 0 0\nvn %.7f %.7f %.7f\n"%tuple(front)+
             "usemtl survey_tex\nf 1/1/1 4/4/1 3/3/1 2/2/1\n")
        model=ET.SubElement(world,"model",{"name":f"surveyed_tag_{i}"})
        cell(model,"static","true")
        cell(model,"pose"," ".join(str(x) for x in (*p,0.,0.,0.)))
        link=ET.SubElement(model,"link",{"name":"tag"})
        vis=ET.SubElement(link,"visual",{"name":"front"})
        cell(vis,"cast_shadows","false")
        cell(ET.SubElement(ET.SubElement(vis,"geometry"),"mesh"),"uri",obj.resolve().as_uri())
        mat=ET.SubElement(vis,"material")
        cell(mat,"ambient","1 1 1 1");cell(mat,"diffuse","1 1 1 1")
        metal=ET.SubElement(ET.SubElement(mat,"pbr"),"metal")
        cell(metal,"albedo_map",pic.resolve().as_uri());cell(metal,"metalness","0");cell(metal,"roughness","1")
        manifest[str(i)]=corners(p-SURVEY_ZERO_W,right,up).tolist()
    ET.indent(tree)
    tree.write(world_file,encoding="utf-8",xml_declaration=True)
    (root/"surveyed_landmarks.json").write_text(json.dumps(dict(tag_family=DICT_NAME,
      detection_corner_side_m=TAG_SIDE,nominal_world_origin_m=SURVEY_ZERO_W.tolist(),
      frame="survey",order="canonical_top_left,top_right,bottom_right,bottom_left",corners=manifest),indent=2)+"\n")


def survey_from_camera(R_camera_survey,t_camera_survey):
    """PnP maps surveyed coordinates into camera optical frame."""
    T=np.eye(4);T[:3,:3]=R_camera_survey;T[:3,3]=np.ravel(t_camera_survey)
    return np.linalg.inv(T)@np.linalg.inv(T_BODY_LEFT)


def pnp_observation(landmarks,ids,pixels,K,D):
    import cv2
    good=[k for k,x in enumerate(ids) if int(x) in landmarks]
    ids=[int(ids[k]) for k in good]
    if len(ids)<2 or len(set(ids))!=len(ids):return None,"few_or_duplicate_tags"
    P=np.concatenate([landmarks[i] for i in ids]).astype(np.float64)
    U=np.concatenate([np.reshape(pixels[k],(4,2)) for k in good]).astype(np.float64)
    if not np.isfinite(U).all():return None,"nonfinite"
    ok,r,t,inl=cv2.solvePnPRansac(P,U,K,D,iterationsCount=150,reprojectionError=1.5,
                                     confidence=.995,flags=cv2.SOLVEPNP_EPNP)
    if not ok or inl is None or len(inl)<8:return None,"few_pnp_inliers"
    active=inl.reshape(-1)
    reliable={ids[j//4] for j in active if sum((i//4)==(j//4) for i in active)>=3}
    if len(reliable)<2:return None,"inliers_from_one_tag"
    ok,r,t=cv2.solvePnP(P[active],U[active],K,D,r,t,True,cv2.SOLVEPNP_ITERATIVE)
    if not ok:return None,"refinement_failed"
    R,_=cv2.Rodrigues(r)
    optical=P[active]@R.T+np.ravel(t)
    if float(optical[:,2].min())<.35 or float(optical[:,2].max())>16.:return None,"range_or_cheirality"
    z=cv2.projectPoints(P[active],r,t,K,D)[0].reshape(-1,2)
    e=np.linalg.norm(z-U[active],axis=1)
    rmse=float(np.sqrt(np.mean(e**2)))
    if rmse>1.10 or float(np.max(e))>2.0:return None,"reprojection"
    B=survey_from_camera(R,t)
    if abs(B[2,3])>.23 or B[2,2]<math.cos(.22):return None,"body_plane_outlier"
    return dict(x_m=float(B[0,3]),y_m=float(B[1,3]),z_m=float(B[2,3]),yaw_rad=yaw(B[:3,:3]),
                reproj_rms_px=rmse,ids=sorted(reliable),inliers=len(active),
                nearest_depth_m=float(optical[:,2].min()),farthest_depth_m=float(optical[:,2].max())),"ok"


class BoundedAid:
    """Short hold then smooth fallback to exact uncorrected VIO. No pose snapping."""
    def __init__(self):
        self.current=np.zeros(3)
        self.target=np.zeros(3)
        self.previous=None
        self.good_s=None
        self.last_s=None

    def candidate(self,t,raw,surveyed):
        x,y,h=raw
        d=np.array([surveyed["x_m"]-x,surveyed["y_m"]-y,wrap(surveyed["yaw_rad"]-h)])
        innovation=d-self.current;innovation[2]=wrap(innovation[2])
        if (not np.isfinite(d).all() or np.linalg.norm(innovation[:2])>1.2 or
                abs(innovation[2])>math.radians(8.)):
            self.previous=None
            return "innovation_or_nan"
        prev=self.previous
        self.previous=(t,d)
        if prev is None or not 0.<=t-prev[0]<=1.2:return "waiting_two_observations"
        if np.linalg.norm((d-prev[1])[:2])>.25 or abs(wrap(d[2]-prev[1][2]))>math.radians(3.):
            return "inconsistent_consecutive_observations"
        self.target=.5*(d+prev[1])
        self.good_s=t
        return "accepted"

    def tick(self,t):
        if self.last_s is None:self.last_s=t
        dt=max(0.,min(.05,t-self.last_s))
        self.last_s=t
        active=self.good_s is not None and 0.<=t-self.good_s<=2.5
        target=self.target if active else np.zeros(3)
        d=target-self.current
        norm=float(np.linalg.norm(d[:2]))
        if norm>0:self.current[:2]+=d[:2]*min(1.,dt*.24/norm)
        self.current[2]+=float(np.clip(wrap(d[2]),-dt*math.radians(1.8),dt*math.radians(1.8)))
        return self.current.copy(),active
