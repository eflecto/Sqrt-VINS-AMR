"""Read-only nearest-bracket trajectory and yaw comparison; Gazebo truth never drives navigation."""
import bisect
import csv
from collections import deque
import math
import os

import endurance_witness as baseline


class DiagnosticWitness(baseline.Witness):
    def __init__(self,node):
        super().__init__(node)
        self.truth_samples=deque(maxlen=70)
        self.pending=deque(maxlen=65)
        self.first_vio=self.first_gt=None
        self.last_match=None
        self.samples=0
        self.xy_sum2=self.yaw_sum2=self.yaw_absmax=0.
        self.lap_diagnostic=[]
        self.stream=open(os.environ["SIRIUS_ALIGNMENT_CSV"],"w",newline="",encoding="utf-8",buffering=1)
        self.writer=csv.writer(self.stream)
        self.writer.writerow(("stamp_s","gt_x_m","gt_y_m","gt_yaw_deg","vio_x_m","vio_y_m","vio_yaw_deg",
                              "error_x_m","error_y_m","error_xy_m","error_yaw_deg","gt_bracket_s"))

    def ground(self,msg):
        super().ground(msg)
        t=baseline.ns(msg.header.stamp)*1e-9
        point,heading=baseline.unpack(msg.pose.pose)
        if not self.truth_samples or t>self.truth_samples[-1][0]:
            self.truth_samples.append((t,point,heading))
        self.match()
        if self.cross_track>.60 and os.environ.get("SIRIUS_DIAGNOSTIC_EARLY_STOP","1")=="1":
            self.stop_status=self.stop_status or "diagnostic_gt_corridor_limit_0p60m"

    def vio(self,msg):
        super().vio(msg)
        t=baseline.ns(msg.header.stamp)*1e-9
        point,heading=baseline.unpack(msg.pose.pose)
        if t>0. and (not self.pending or t>self.pending[-1][0]):
            self.pending.append((t,point,heading))
        self.match()

    def match(self):
        if len(self.truth_samples)<2:return
        ts=[row[0] for row in self.truth_samples]
        while self.pending and self.pending[0][0]<=ts[-1]:
            t,p,h=self.pending.popleft()
            k=bisect.bisect_left(ts,t)
            if k<1 or k>=len(ts) or ts[k]-ts[k-1]>.100: continue
            lo,hi=self.truth_samples[k-1],self.truth_samples[k]
            frac=(t-lo[0])/(hi[0]-lo[0])
            pgt=tuple(a+frac*(b-a) for a,b in zip(lo[1],hi[1]))
            hgt=baseline.wrap(lo[2]+frac*baseline.wrap(hi[2]-lo[2]))
            if self.first_vio is None:
                self.first_vio=(p,h)
                self.first_gt=(pgt,hgt)
            x,y,_,yaw=baseline.relative_to_start(p,h,*self.first_vio)
            a,b,_,ayaw=baseline.relative_to_start(pgt,hgt,*self.first_gt)
            err=math.hypot(x-a,y-b)
            rotation=math.degrees(baseline.wrap(yaw-ayaw))
            self.samples+=1
            self.xy_sum2+=err*err
            self.yaw_sum2+=rotation*rotation
            self.yaw_absmax=max(self.yaw_absmax,abs(rotation))
            self.writer.writerow((t,a,b,math.degrees(ayaw),x,y,math.degrees(yaw),
                                  x-a,y-b,err,rotation,hi[0]-lo[0]))
            self.last_match=(t,err,rotation)
            while len(self.lap_diagnostic)<len(self.laps):
                lap=self.laps[len(self.lap_diagnostic)]
                if t<lap["stamp"]: break
                self.lap_diagnostic.append(dict(lap=lap["index"],stamp_s=lap["stamp"],
                    elapsed_since_lap_s=t-lap["stamp"],distance_m=lap["actual_distance_m"],
                    aligned_xy_error_m=err,aligned_yaw_error_deg=rotation))

    def summary(self,args,passed=False):
        result=super().summary(args,passed)
        result.update(interpolated_ate_pairs=self.samples,
            interpolated_ate_xy_rmse_m=math.sqrt(self.xy_sum2/self.samples) if self.samples else None,
            yaw_rmse_deg=math.sqrt(self.yaw_sum2/self.samples) if self.samples else None,
            yaw_abs_max_deg=self.yaw_absmax, lap_xy_yaw_diagnostic=self.lap_diagnostic)
        return result


if __name__=="__main__":
    baseline.Witness=DiagnosticWitness
    raise SystemExit(baseline.main())
