import json
import runpy
import sys
from pathlib import Path
from sirius_perception.tracker import PersonTracker, overlap

out=Path(__file__).resolve().parent
original=PersonTracker.detect
def inspect_detect(self, rgb):
    before=self.box
    result=original(self,rgb)
    if self.frame_count==121:
        payload={"frame":120,"tracked_box_before_detection":before,
                 "detections":[{"box":box,"confidence":score,
                                "iou":overlap(before,box) if before else None}
                               for box,score in result]}
        (out/"loss-frame120.json").write_text(json.dumps(payload,indent=2))
    return result
PersonTracker.detect=inspect_detect
sys.argv=[str(out/"replay-full.py"),
          "/home/sirius_robot/sirius_ws/recordings/msmpt-16418518/sequences-test/s2/out_0.db3",
          "/home/sirius_robot/sirius_ws/benchmarks/msmpt-s2/yolo26n-fp32.onnx",
          str(out/"diagnostic-full.csv")]
runpy.run_path(str(out/"replay-full.py"),run_name="__main__")

