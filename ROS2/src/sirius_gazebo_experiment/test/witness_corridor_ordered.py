"""Evaluate physical distance and fixed in-order map checkpoints, never driving the robot."""
import argparse
import json
import math
from pathlib import Path
import time

import rclpy
import endurance_witness as baseline
from witness_corridor import CorridorWitness
from sirius_gazebo_experiment.corridor_network import sector

CHECKPOINTS=tuple(range(25,2000,25))


class OrderedWitness(CorridorWitness):
    def __init__(self,node):
        super().__init__(node)
        self.fixed=[]
        self.reached=[]
        for s in CHECKPOINTS:
            piece=next(q for q in self.route.pieces if q.s<=s<=q.s+q.length)
            x,y,_=piece.xyh(s-piece.s)
            self.fixed.append(dict(along_m=s,x_m=x,y_m=y,sector=sector(x,y)))

    def ground(self,msg):
        super().ground(msg)
        if len(self.reached)>=len(self.fixed) or self.latest_truth is None:return
        t,x,y,_=self.latest_truth
        cp=self.fixed[len(self.reached)]
        delta=math.hypot(x-cp["x_m"],y-cp["y_m"])
        projected,_,_,cross,_=self.route.nearest(x,y)
        if (delta<=1.0 and cross<=.60 and abs(projected-cp["along_m"])<=1.25 and
                abs(self.progress-cp["along_m"])<=1.4):
            self.reached.append(dict(index=len(self.reached)+1,**cp,stamp_s=t,actual_x_m=x,actual_y_m=y,
                                    distance_to_checkpoint_m=delta,cumulative_physical_m=self.distance,
                                    unwrapped_projected_m=self.progress))

    def summary(self,args,passed=False):
        q=super().summary(args,passed)
        q.update(ordered_checkpoints_total=len(self.fixed), ordered_checkpoints=self.reached,
                 ordered_along_m=self.reached[-1]["along_m"] if self.reached else 0,
                 unwrapped_ground_truth_projected_progress_m=self.progress,
                 remaining_checkpoints=self.fixed[len(self.reached):])
        return q


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--distance-m",type=float,required=True)
    ap.add_argument("--timeout",type=float,required=True)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    if args.distance_m!=2000:
        raise ValueError("This witness is frozen to the 2-km ordered corridor benchmark")
    rclpy.init()
    n=rclpy.create_node("sirius_read_only_ordered_corridor_witness")
    w=OrderedWitness(n)
    start=time.monotonic()
    next_log=start
    motion_failures=[]
    try:
        while time.monotonic()-start<args.timeout and w.distance<args.distance_m and w.stop_status is None:
            rclpy.spin_once(n,timeout_sec=.03)
            if time.monotonic()>=next_log:
                q=w.summary(args)
                args.out.write_text(json.dumps(q,indent=2)+"\n")
                print(f"corridor status: {w.distance:.3f} actual metres, "
                      f"{q['ordered_along_m']:.0f} ordered metres, "
                      f"{len(w.reached)}/{len(w.fixed)} checkpoints, {len(w.sector_m)} sectors, "
                      f"sim {w.clock:.3f}s, RTF {q['rtf']:.3f}, {w.status}",flush=True)
                next_log=time.monotonic()+15
            if w.clock>18 and w.movement_start is None:
                w.stop_status="no_motion_after_warmup"
            if (w.clock>18 and w.rates.get("vio_visual",baseline.Rate()).count>30
                    and w.clock-w.rates["vio_visual"].last>2):
                w.stop_status="visual_updates_absent_for_2_sim_seconds"
        q=w.summary(args)
        if w.distance<args.distance_m:motion_failures.append("distance")
        if w.stop_status:motion_failures.append(w.stop_status)
        if w.max_wheel>12.000001 or w.max_actual<.69 or w.reverse_distance>.10:motion_failures.append("wheel/speed/sign")
        if w.cross_track>.60:motion_failures.append("left the intended physical corridor")
        for k,low,high in [("vio_visual",18,32),("vio_prediction",100,210),("imu",155,210),
                           ("nav_left",22,32),("nav_right",22,32),("control",46,51)]:
            if not low<=q["rates_hz"].get(k,0.)<=high:motion_failures.append("rate:"+k)
        # The independent debug-image transport is not a navigation observation.
        track_hz=q["rates_hz"].get("native_tracks",0.)
        ordered_map_pass=(len(w.reached)==len(w.fixed) and len({p["sector"] for p in w.reached})==9)
        if not ordered_map_pass:motion_failures.append("fixed_ordered_checkpoints_or_sector_coverage")
        final=w.summary(args,not motion_failures)
        final.update(failures=motion_failures, ordered_map_pass=ordered_map_pass, native_debug_hz=track_hz,
                     native_debug_rate_in_expected_range=4.1<=track_hz<=6.5)
        args.out.write_text(json.dumps(final,indent=2)+"\n")
        print(json.dumps(final),flush=True)
        return bool(motion_failures)
    finally:
        w.stream.close()
        n.destroy_node()
        if rclpy.ok():rclpy.shutdown()


if __name__=="__main__":
    raise SystemExit(main())
