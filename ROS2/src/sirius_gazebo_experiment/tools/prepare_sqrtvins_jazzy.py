"""Build-only compatibility layer for the audited upstream sqrtVINS snapshot.

It changes no estimator, timestamps or synchronization policy. An optional display-only interval reduces debug image load. Run it on the
separate estimator checkout, never on this repository or a dirty checkout.
"""
import argparse
from pathlib import Path
import subprocess

PIN="30fafc89d89cfb896d06fdaa68fbda8545e02e9f"


def prepare(root):
    sha=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    if sha!=PIN:
        raise ValueError(f"unexpected sqrtVINS HEAD: {sha}; expected {PIN}")
    status=subprocess.check_output(["git","-C",str(root),"status","--porcelain","-uno"],text=True)
    if status.strip():
        raise ValueError("Use a clean, separate checkout of the pinned source.")
    common=("tf2_geometry_msgs/tf2_geometry_msgs","tf2/transform_datatypes")
    wrappers={
        "ROS2Visualizer.h":(*common,"tf2/LinearMath/Quaternion",
             "image_transport/image_transport","message_filters/subscriber",
             "message_filters/sync_policies/approximate_time","message_filters/time_synchronizer",
             "tf2_ros/transform_broadcaster","cv_bridge/cv_bridge"),
        "ROSVisualizerHelper.h":common,
    }
    for filename,headers in wrappers.items():
        path=root/"ov_srvins/src/ros"/filename
        src=path.read_text(encoding="utf-8")
        for relative in headers:
            old=f"#include <{relative}.h>"
            if src.count(old)!=1: raise ValueError("upstream changed: "+relative)
            new=f"#if __has_include(<{relative}.hpp>)\n#include <{relative}.hpp>\n#else\n{old}\n#endif"
            src=src.replace(old,new)
        path.write_text(src,encoding="utf-8")
    # Publication-only optional debug limit. The camera callback, state,
    # synchronizer, feature tracking and numerical update remain untouched.
    path=root/"ov_srvins/src/ros/ROS2Visualizer.cpp"
    src=path.read_text(encoding="utf-8")
    advert='  it_pub_tracks = it.advertise("trackhist", 2);'
    gate='  last_visualization_timestamp_image = _app->get_state()->timestamp;'
    if src.count(advert)!=1 or src.count(gate)!=1:
        raise ValueError("upstream debug publication site changed")
    src=src.replace(advert,advert+'''
  if (!node->has_parameter("sirius_review_track_period_sec")) {
    node->declare_parameter<double>("sirius_review_track_period_sec", 0.0);
  }''')
    src=src.replace(gate,'''  double review_period = 0.0;
  _node->get_parameter<double>("sirius_review_track_period_sec", review_period);
  if (review_period > 0 && _app->initialized() &&
      last_visualization_timestamp_image > 0 &&
      _app->get_state()->timestamp - last_visualization_timestamp_image < review_period)
    return;
'''+gate)
    path.write_text(src,encoding="utf-8")
    path=root/"ov_srvins/src/initializer/dynamic/DynamicInitializer.cpp"
    src=path.read_text(encoding="utf-8")
    if "std::ofstream outfile;" not in src: raise ValueError("upstream initializer changed")
    if "#include <fstream>" not in src:
        start=src.index("#include")
        src=src[:start]+"#include <fstream>\n"+src[start:]
        path.write_text(src,encoding="utf-8")
    path=root/"ov_srvins/cmake/ROS2.cmake"
    src=path.read_text(encoding="utf-8")
    anchor="find_package(image_transport REQUIRED)"
    if src.count(anchor)!=1: raise ValueError("upstream ROS2.cmake changed")
    src=src.replace(anchor,anchor+"\nfind_package(message_filters REQUIRED)")
    src=src.replace("        image_transport\n","        image_transport\n        message_filters\n",1)
    path.write_text(src,encoding="utf-8")


if __name__=="__main__":
    pp=argparse.ArgumentParser(description=__doc__)
    pp.add_argument("checkout",type=Path)
    prepare(pp.parse_args().checkout)
