"""Physical wall contact terminates only this Gazebo test. No GT is used for control."""
import argparse
import json
import time
from pathlib import Path

import rclpy
from std_msgs.msg import String

import endurance_witness as baseline
from witness_corridor_ordered import OrderedWitness
from sirius_gazebo_experiment.contact_profile import collision_pair


class ContactOnlyWitness(OrderedWitness):
    def __init__(self,node):
        super().__init__(node)
        self.event=None
        self.floor_ignored=0
        self.first_zero_ns=None
        self.zero_count=0
        self.n.create_subscription(String,"/sirius_gz/diagnostic/sim_contact",self.read_event,20)

    def status_cb(self,msg):
        self.status=msg.data

    def read_event(self,msg):
        p=json.loads(msg.data)
        kind=collision_pair(*p["pairs"])
        if p["kind"]=="floor_ignored" and kind=="floor":
            self.floor_ignored=max(p["count"],self.floor_ignored)
        elif p["kind"]=="physical_wall_contact" and kind=="wall" and p["points"] and not self.event:
            self.event=p
            print("Gazebo physical wall contact:",json.dumps(p),flush=True)

    def wheels(self,msg):
        super().wheels(msg)
        if not self.event:return
        mark=baseline.ns(msg.header.stamp)
        if mark>=self.event["received_sim_ns"] and list(msg.velocity)==[0.,0.]:
            if self.first_zero_ns is None:self.first_zero_ns=mark
            self.zero_count+=1
        elif mark>=self.event["received_sim_ns"]:
            self.zero_count=0

    def shutdown_for_contact(self):
        return self.event is not None and self.zero_count>=3

    def summary(self,args,passed=False):
        q=super().summary(args,passed)
        q.update(wall_event=self.event,floor_contacts_ignored=self.floor_ignored,
                 zero_commands_observed=self.zero_count,
                 contact_to_first_zero_sim_ms=(self.first_zero_ns-self.event["source_sim_ns"])/1e6
                    if self.first_zero_ns is not None and self.event and self.event["source_sim_ns"] else None)
        return q


def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--distance-m",type=float,required=True)
    a.add_argument("--timeout",type=float,required=True)
    a.add_argument("--out",type=Path,required=True)
    a.add_argument("--expect-fixture-contact",action="store_true")
    p=a.parse_args()
    rclpy.init()
    node=rclpy.create_node("read_only_sirius_physical_contact_witness")
    w=ContactOnlyWitness(node)
    elapsed=time.monotonic()+p.timeout
    next_log=0.
    try:
        while time.monotonic()<elapsed and w.distance<p.distance_m and w.stop_status is None:
            rclpy.spin_once(node,timeout_sec=.03)
            if w.shutdown_for_contact():break
            if time.monotonic()>=next_log:
                q=w.summary(p)
                p.out.write_text(json.dumps(q,indent=2)+"\n")
                print(f"corridor status: {w.distance:.3f} m physical, {q['ordered_along_m']} m in order, "
                      f"{len(w.sector_m)} sectors, sim {w.clock:.3f}, RTF {q['rtf']:.3f}, {w.status}",flush=True)
                next_log=time.monotonic()+15.
        q=w.summary(p)
        failures=[]
        if p.expect_fixture_contact:
            if not w.shutdown_for_contact():failures.append("fixture_no_sensor_and_zero_proof")
            elif not any("wall_district_stop_fixture" in n for n in w.event["pairs"]):
                failures.append("fixture_wrong_wall")
            if w.floor_ignored<2:failures.append("fixture_no_real_floor_negative_control")
            if w.distance<1.5:failures.append("fixture_contact_before_driving")
            delta=q["contact_to_first_zero_sim_ms"]
            if delta is None or not 0.<=delta<=75.:failures.append("fixture_safe_stop_latency")
        else:
            if w.event:failures.append("physical_wall_contact")
            if w.distance<p.distance_m and not w.event:failures.append("incomplete_distance_timeout_or_infrastructure")
            if w.max_wheel>12.000001 or w.max_actual<.69 or w.reverse_distance>.10:failures.append("wheel/speed/sign")
            # Physical cross-track is audit evidence, not an actuator or a reason to stop.
            for k,lo,hi in [("vio_visual",18,32),("vio_prediction",100,210),("imu",155,210),
                            ("nav_left",22,32),("nav_right",22,32),("control",46,51)]:
                if not lo<=q["rates_hz"].get(k,0.)<=hi:failures.append("rate:"+k)
            if p.distance_m>=2000 and not (len(w.reached)==len(w.fixed) and len({a["sector"] for a in w.reached})==9):
                failures.append("fixed_ordered_checkpoints_or_sector_coverage")
        if w.stop_status:failures.append(w.stop_status)
        final=w.summary(p,not failures)
        final.update(failures=failures,fixture_pass=p.expect_fixture_contact and not failures,
                     ordered_map_pass=(len(w.reached)==len(w.fixed) and len({a["sector"] for a in w.reached})==9),
                     native_debug_hz=q["rates_hz"].get("native_tracks",0.),
                     terminal_cause="physical_wall_contact" if w.event else "target_distance" if w.distance>=p.distance_m
                                    else "infrastructure_or_timeout")
        p.out.write_text(json.dumps(final,indent=2)+"\n")
        print(json.dumps(final),flush=True)
        return bool(failures)
    finally:
        w.stream.close()
        node.destroy_node()
        if rclpy.ok():rclpy.shutdown()


if __name__=="__main__":
    raise SystemExit(main())
