from pathlib import Path
import bisect,csv,json,math,statistics
p=Path.cwd()
def rows(n):
    with (p/n).open() as f:return list(csv.DictReader(f))
a=[{k:float(v) for k,v in r.items()} for r in rows("sirius-corridor-2km.aligned.csv")]
ctrl=[{**r,"time":int(r["stamp_ns"])/1e9} for r in rows("Control_log.csv")]
ct=[r["time"] for r in ctrl]
def q(v,p):
    v=sorted(v);i=(len(v)-1)*p;j=int(i); return v[j]+(i-j)*(v[min(j+1,len(v)-1)]-v[j])
def cp(x):
    i=next(i for i,r in enumerate(a) if r["gt_x_m"]>=x)
    b,c=a[max(0,i-1)],a[i]
    d=(x-b["gt_x_m"])/(c["gt_x_m"]-b["gt_x_m"]) if c["gt_x_m"]>b["gt_x_m"] else 0.
    r={k:b[k]+(c[k]-b[k])*d for k in b}
    j=min(range(len(ct)),key=lambda j:abs(ct[j]-r["stamp_s"]))
    m=ctrl[j];wl,wr=map(float,(m["left_rad_s"],m["right_rad_s"]))
    return dict(x_actual_m=x,sim_time_s=r["stamp_s"],left_of_route_actual_m=r["gt_y_m"],
                left_of_route_vio_m=r["vio_y_m"],vio_minus_actual_y_m=r["vio_y_m"]-r["gt_y_m"],
                actual_yaw_deg=r["gt_yaw_deg"],vio_yaw_deg=r["vio_yaw_deg"],
                vio_minus_actual_yaw_deg=r["error_yaw_deg"],left_command_rad_s=wl,right_command_rad_s=wr,
                right_minus_left_rad_s=wr-wl,commanded_z_yaw_rad_s=.08/.5*(wr-wl),
                controller_sample_offset_s=ct[j]-r["stamp_s"])
table=[cp(x) for x in range(0,151,25)]
first=table[-1]["sim_time_s"]
during=[r for r in a if 5.1<=r["stamp_s"]<=first]
sub=[r for r in ctrl if 5.1<=r["time"]<=first and r["latest_status"]=="tracking"]
diff=[float(r["right_rad_s"])-float(r["left_rad_s"]) for r in sub]
def rms(v): return math.sqrt(statistics.mean(x*x for x in v))
S={"archive":17251745395,"run":50348162436,
   "definition":"interpolate between paired visual/diagnostic samples at fixed crossings of actual x in the initial frame; positive y = left outbound; one initial frame, no later alignment fit",
   "actual_cross_150":table[-1],"rows":len(during),"moving_samples":len(sub),
   "start_anchor_stamp_s":a[0]["stamp_s"],"pair_bracket_p95_s":q([r["gt_bracket_s"] for r in during],.95),
   "y_error_rms_m":rms([r["error_y_m"] for r in during]),
   "yaw_error_rms_deg":rms([r["error_yaw_deg"] for r in during]),
   "actual_yaw_rms_deg":rms([r["gt_yaw_deg"] for r in during]),
   "estimated_yaw_rms_deg":rms([r["vio_yaw_deg"] for r in during]),
   "right_minus_left_median":q(diff,.5),"right_minus_left_p05_p95":[q(diff,.05),q(diff,.95)],
   "right_minus_left_rms":rms(diff),"actual_y_0_to_150_peak_m":max(abs(r["gt_y_m"]) for r in during),
   "visual_pos_y_0_to_150_peak_m":max(abs(r["vio_y_m"]) for r in during),"recorded_checkpoint_150":False}
with (p/"Sirius-first-straight-0-150m.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=table[0]);w.writeheader();w.writerows(table)
(p/"Sirius-first-straight-0-150m.json").write_text(json.dumps(S,indent=2)+"\n")
print(json.dumps(S))
for t in table: print({k:round(v,5) for k,v in t.items()})
