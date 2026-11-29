from pathlib import Path
import shlex,subprocess,difflib
root=Path.cwd()
ws=Path.home()/'sqrtvins_ws'
src=ws/'src/sqrtVINS/ov_srvins/src'
build=ws/'build/ov_srvins'
def make_source(rel, edits):
    before=(src/rel).read_text();after=before
    for old,new in edits:
        if after.count(old)!=1: raise ValueError((rel,old,after.count(old)))
        after=after.replace(old,new)
    out=root/Path(rel).name;out.write_text(after)
    return ''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/ov_srvins/src/'+rel,tofile='b/ov_srvins/src/'+rel))
patch=make_source('run_subscribe_msckf.cpp',[('  params.print_and_load(parser);\n  params.use_multi_threading_subs = true;','  params.use_multi_threading_subs = true;\n  params.print_and_load(parser);')])
patch+=make_source('ros/ROS2Visualizer.cpp',[
('  sub_imu = _node->create_subscription<sensor_msgs::msg::Imu>(\n      topic_imu, rclcpp::SensorDataQoS(),','  int imu_queue_depth = 5;\n  parser->parse_config("ros_imu_queue_depth", imu_queue_depth, false);\n  if (imu_queue_depth < 1) throw std::invalid_argument("ros_imu_queue_depth must be positive");\n  auto imu_qos = rclcpp::SensorDataQoS();\n  imu_qos.keep_last(imu_queue_depth);\n  sub_imu = _node->create_subscription<sensor_msgs::msg::Imu>(\n      topic_imu, imu_qos,'),
('        sync_pol(10), *image_sub0, *image_sub1);','        sync_pol(10), *image_sub0, *image_sub1);\n    double stereo_max_interval = 0.0;\n    parser->parse_config("ros_stereo_max_interval_s", stereo_max_interval, false);\n    if (stereo_max_interval < 0.0) throw std::invalid_argument("ros_stereo_max_interval_s must be nonnegative");\n    if (stereo_max_interval > 0.0)\n      sync->setMaxIntervalDuration(rclcpp::Duration::from_seconds(stereo_max_interval));'),
('  thread_update_running = true;\n  std::thread thread([&] {','  thread_update_running = true;\n  auto process_queue = [this, imu_timestamp = message.timestamp] {'),
('          message.timestamp - _app->get_state()->calib_dt_CAMtoIMU->value()(0);','          imu_timestamp - _app->get_state()->calib_dt_CAMtoIMU->value()(0);'),
('    thread_update_running = false;\n  });\n\n  // If we are single threaded, then run single threaded\n  // Otherwise detach this thread so it runs in the background!\n  if (!_app->get_params().use_multi_threading_subs) {\n    thread.join();\n  } else {\n    thread.detach();\n  }','    thread_update_running = false;\n  };\n  if (_app->get_params().use_multi_threading_subs) {\n    std::thread(process_queue).detach();\n  } else {\n    process_queue();\n  }')
])
(root/'ros-input.patch').write_text(patch)
for target,rel in [('ov_srvins_lib','ros/ROS2Visualizer.cpp'),('run_subscribe_msckf','run_subscribe_msckf.cpp')]:
    conf=build/'CMakeFiles'/(target+'.dir')
    flags=(conf/'flags.make').read_text().splitlines()
    args=['c++']
    for prefix in ['CXX_DEFINES =','CXX_INCLUDES =','CXX_FLAGS =']:
        args+=shlex.split(next(s.split(' = ',1)[1] for s in flags if s.startswith(prefix)))
    obj=root/(Path(rel).stem+'.o')
    print('compiling',target,flush=True)
    subprocess.run(args+['-g0','-iquote',str((src/rel).parent),'-c',str(root/Path(rel).name),'-o',str(obj)],cwd=build,check=True)
    cmd=shlex.split((conf/'link.txt').read_text());cmd[cmd.index('-o')+1]=str(root/('libov_srvins_lib.so' if target=='ov_srvins_lib' else target))
    cmd=[str(obj) if s.endswith('/'+rel+'.o') or s.endswith('/'+Path(rel).name+'.o') else s for s in cmd]
    subprocess.run(cmd,cwd=build,check=True)
print('BUILD_OK',flush=True)
