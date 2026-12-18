"""Run the same route law as the ROS graph, with an ideal plant and no hardware."""
import argparse
import json
from math import hypot
from .model import Route, propagate


def run(route=None, initial=(0., .08, 0.), dt=.033, limit=2000):
    route = route or Route([(0,0,0,.25),(1,0,0,.25),(2,0,0,.25),(3,0,0,.25)])
    pose = initial
    peak = 0.
    for step in range(limit):
        cmd = route.command(pose)
        peak = max(peak, abs(cmd.left), abs(cmd.right))
        if cmd.status != "tracking":
            break
        pose = propagate(pose,cmd,dt)
    return {"status": cmd.status, "steps": step+1, "x_m": pose[0], "y_m": pose[1],
            "goal_error_m": hypot(pose[0]-route.points[-1][0],pose[1]-route.points[-1][1]),
            "max_wheel_rad_s":peak, "last_right_left_rad_s":[cmd.right,cmd.left]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--route", help="CSV route; default: 3 m straight")
    args = parser.parse_args()
    report = run(Route.from_csv(args.route) if args.route else None)
    print(json.dumps(report, allow_nan=False))
    return 0 if report["status"] == "goal" else 1


if __name__ == "__main__":
    raise SystemExit(main())
