"""Read-only validated route coverage for the broad corridor profile."""
import collections
import math
import os

import diagnose_endurance as diag
import endurance_witness as baseline
from sirius_control_experiment.model import Params
from sirius_gazebo_experiment.corridor_network import CorridorRoute, sector


class CorridorWitness(diag.DiagnosticWitness):
    def __init__(self,node):
        super().__init__(node)
        self.route=CorridorRoute(Params())
        self.sector_m=collections.defaultdict(float)
        self.seen_bins=set()
        self.last_xy=None
        self.straight_peak=0.
        self.corner_peak=0.
        self.curve_samples=0

    def ground(self,msg):
        prev=self.distance
        super().ground(msg)
        if not self.latest_truth:return
        _,x,y,_=self.latest_truth
        advance=self.distance-prev
        s,h,k,cross,signed=self.route.nearest(x,y)
        if advance>0:
            self.sector_m[sector(x,y)]+=advance
            if cross<=.60:
                self.seen_bins.add(int((s%self.route.perimeter)//10))
        if self.wb:
            t,_,_,_=self.last
            a=self.wb[0]
            if t-a[0]>.16:
                actual=math.hypot(x-a[1],y-a[2])/(t-a[0])
                if abs(k)<1e-6:
                    self.straight_peak=max(self.straight_peak,actual)
                else:
                    self.corner_peak=max(self.corner_peak,actual)
                    self.curve_samples+=1

    def summary(self,args,passed=False):
        q=super().summary(args,passed)
        q.update(network_perimeter_m=self.route.perimeter,ground_truth_sector_distance_m=dict(self.sector_m),
                 unique_route_bins_of_10m=len(self.seen_bins),
                 possible_route_bins_of_10m=math.ceil(self.route.perimeter/10),
                 peak_straight_physics_m_s=self.straight_peak,peak_curved_physics_m_s=self.corner_peak,
                 curvature_samples=self.curve_samples)
        return q


if __name__=="__main__":
    baseline.Witness=CorridorWitness
    raise SystemExit(baseline.main())
