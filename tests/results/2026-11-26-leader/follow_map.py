"""Offline top-down camera with a metre-accurate moving viewport."""
import cv2
import numpy as np
from scipy.spatial.transform import Rotation


class FollowMap:
    def __init__(self, rows, pose_file):
        states = np.genfromtxt(pose_file, names=True, delimiter=',')
        stamps = np.asarray([r['stamp']*1e-9 for r in rows])
        state_times = states['stamp_s']
        hi = np.searchsorted(state_times, stamps).clip(1, len(states)-1)
        idx = np.where(stamps-state_times[hi-1] < state_times[hi]-stamps, hi-1, hi)
        q = np.column_stack([states[k][idx] for k in ('qx','qy','qz','qw')])
        rot = Rotation.from_quat(q).as_matrix()
        pos = np.column_stack([states[k][idx] for k in 'xyz'])
        camera = (pos + rot@np.array([-.00552000012249,.00510000018403,.0117399999872]))[:,:2]
        anchor = next(i for i,r in enumerate(rows) if 'robot' in r)
        ahead = rot[anchor,:2,2]
        ahead = ahead/np.linalg.norm(ahead)
        axes = np.array([ahead,[-ahead[1],ahead[0]]])
        self.xy = (camera-camera[anchor])@axes.T
        self.valid = abs(stamps-state_times[idx])<.025
        self.times = stamps-stamps[0]
        self.center = self.xy[0].copy()
        points = np.concatenate([self.xy[self.valid],np.array([r['world'] for r in rows if 'world' in r]).reshape(-1,2)])
        self.overview = .5*(points.min(axis=0)+points.max(axis=0))
        self.wide = max(18, 1.16*max(np.ptp(points[:,1]),np.ptp(points[:,0])*404/360))
        self.previous_knot = None
        self.segment = None
        self.origin = points.max(axis=0)+2
        self.density = 24.
        height,width = np.ceil((self.origin-points.min(axis=0)+2)*self.density).astype(int)
        self.trace = np.zeros((height,width,3),np.uint8)
        self.close_span = 15.
        self.knots = []
        self.completed_segments = []

    def pixel(self, point):
        y,x = (self.origin-np.asarray(point))*self.density
        return round(x),round(y)

    def draw(self, image, i, row):
        robot = self.xy[i]
        t = self.times[i]
        dt = self.times[i]-self.times[i-1] if i else 0
        if i and self.valid[i-1:i+1].all() and dt<.5:
            cv2.line(self.trace,self.pixel(self.xy[i-1]),self.pixel(robot),(240,172,66),3,cv2.LINE_AA)
        if 'knot' in row:
            p = self.pixel(row['knot'])
            if self.segment==row['segment'] and self.previous_knot is not None:
                cv2.line(self.trace,self.previous_knot,p,(120,235,95),4,cv2.LINE_AA)
            elif self.knots:
                self.completed_segments.append(np.asarray(self.knots))
                self.knots=[]
            self.knots.append(row['knot'])
            self.previous_knot,self.segment = p,row['segment']
        # North stays fixed. Bias the close view slightly towards the measured leader.
        offset = np.array(row.get('world',robot))-robot
        distance = np.linalg.norm(offset)
        move = 1-np.exp(-max(dt,0)/.35)
        self.center += move*(robot + .25*offset - self.center)
        self.close_span += move*(max(15.,2.3*distance+3)-self.close_span)
        zoom = np.clip(min((t-3)/6,(self.times[-1]-t-3)/6),0,1)
        zoom = zoom*zoom*(3-2*zoom)
        center = (1-zoom)*self.overview+zoom*self.center
        span = np.exp((1-zoom)*np.log(self.wide)+zoom*np.log(self.close_span))
        scale = 404/span
        def screen(point):
            f,l = np.asarray(point)-center
            return round(202-l*scale),round(180-f*scale)
        cx,cy = self.pixel(center)
        ratio = scale/self.density
        affine = np.float32([[ratio,0,202-ratio*cx],[0,ratio,180-ratio*cy]])
        panel = np.full((360,404,3),(34,31,27),np.uint8)
        step = 2 if span<32 else 5 if span<80 else 10
        lo = np.floor((center-span)/step).astype(int)
        hi = np.ceil((center+span)/step).astype(int)
        for k in range(lo[0],hi[0]+1):
            y = screen((step*k,center[1]))[1]
            cv2.line(panel,(0,y),(403,y),(57,52,46),1)
        for k in range(lo[1],hi[1]+1):
            x = screen((center[0],step*k))[0]
            cv2.line(panel,(x,0),(x,359),(57,52,46),1)
        if zoom<.99:
            def line(points,color,width):
                if len(points)>1:
                    xy=np.rint([202,180]-(points[:,::-1]-center[::-1])*scale).astype(np.int32)
                    cv2.polylines(panel,[xy],False,color,width,cv2.LINE_AA)
            line(self.xy[self.valid],(77,73,66),1)
            line(self.xy[:i+1][self.valid[:i+1]],(240,172,66),2)
            for seg in self.completed_segments:
                line(seg,(120,235,95),2)
            line(np.asarray(self.knots),(120,235,95),2)
        history = cv2.warpAffine(self.trace,affine,(404,360))
        if ratio<.3:
            history=cv2.dilate(history,np.ones((3,3),np.uint8))
        panel=np.maximum(panel,history)
        if self.valid[i]:
            rp=screen(robot)
            h=np.array(row.get('heading',[1.,0.]))
            tip=screen(robot+h*max(.65,13/scale))
            cv2.circle(panel,rp,5,(240,172,66),-1,cv2.LINE_AA)
            cv2.arrowedLine(panel,rp,tip,(240,172,66),2,cv2.LINE_AA,tipLength=.45)
        if 'world' in row:
            p=screen(row['world'])
            cv2.circle(panel,p,7,(120,235,95),2,cv2.LINE_AA)
            cv2.circle(panel,p,2,(120,235,95),-1)
        image[90:450,659:1063]=panel
        title='Route overview' if zoom<.5 else 'Following the robot'
        cv2.putText(image,title,(661,65),0,.55,(242,241,233),1,cv2.LINE_AA)
        cv2.putText(image,f'Grid {step} m',(960,65),0,.46,(178,172,156),1,cv2.LINE_AA)
