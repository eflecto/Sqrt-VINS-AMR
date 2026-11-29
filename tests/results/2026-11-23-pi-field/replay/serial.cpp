#include "core/VioManager.h"
#include "core/VioManagerOptions.h"
#include "state/State.h"
#include "track/TrackBase.h"
#include "utils/opencv_yaml_parse.h"

#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>

class ObservedVio : public ov_srvins::VioManager {
public:
  using VioManager::VioManager;

  size_t write_left_tracks(std::ostream& out, double stamp) {
    const auto observations = trackFEATS->get_last_obs();
    const auto ids = trackFEATS->get_last_ids();
    if (!observations.count(0) && !ids.count(0)) return 0;
    const auto& left = observations.at(0);
    const auto& left_ids = ids.at(0);
    if (left.size() != left_ids.size()) throw std::runtime_error("Misaligned feature IDs");
    size_t omitted = 0;
    for (size_t i = 0; i < left.size(); ++i) {
      const auto p = left[i].pt;
      if (!std::isfinite(p.x) || !std::isfinite(p.y) || p.x < 0 || p.y < 0 ||
          p.x >= 640 || p.y >= 480) {
        ++omitted;
        continue;
      }
      out << std::fixed << std::setprecision(9) << stamp << ',' << left_ids[i] << ','
          << std::setprecision(6) << p.x << ',' << p.y << '\n';
    }
    return omitted;
  }
};

static void read_bytes(char* dst, size_t n) {
  if (!std::cin.read(dst, n)) throw std::runtime_error("Truncated sensor input");
}

int main(int argc, char** argv) {
  if (argc != 4) return 2;
  auto yaml = std::make_shared<ov_core::YamlParser>(argv[1]);
  ov_srvins::VioManagerOptions options;
  options.print_and_load(yaml);
  if (!yaml->successful() || options.downsample_cameras) return 3;
  options.use_multi_threading_subs = false;
  cv::setRNGSeed(42);
  ov_core::Printer::setPrintLevel("WARNING");
  ObservedVio vio(options);
  std::ofstream poses(argv[2]);
  std::ofstream tracks(argv[3]);
  if (!poses || !tracks) return 4;
  poses << "stamp_s,x,y,z,vx,vy,vz,bgx,bgy,bgz,bax,bay,baz,qx,qy,qz,qw,msckf_points\n"
        << std::setprecision(17);
  tracks << "stamp_s,id,u,v\n";
  char type;
  size_t frames = 0, states = 0, omitted_pixels = 0;
  double last_stamp = -std::numeric_limits<double>::infinity();
  while (std::cin.get(type)) {
    double stamp;
    read_bytes(reinterpret_cast<char*>(&stamp), sizeof(stamp));
    if (type == 'I') {
      double values[6];
      read_bytes(reinterpret_cast<char*>(values), sizeof(values));
      ov_core::ImuData imu;
      imu.timestamp = stamp;
      imu.wm << values[0],values[1],values[2];
      imu.am << values[3],values[4],values[5];
      vio.feed_measurement_imu(imu);
      continue;
    }
    if (type != 'C') return 5;
    ov_core::CameraData cam;
    cam.timestamp = stamp;
    cam.sensor_ids = {0,1};
    for (size_t i = 0; i < 2; ++i) {
      cv::Mat image(480,640,CV_8UC1);
      read_bytes(reinterpret_cast<char*>(image.data), image.total());
      cam.images.push_back(image);
      cam.masks.push_back(cv::Mat::zeros(480,640,CV_8UC1));
    }
    vio.feed_measurement_camera(cam);
    omitted_pixels += vio.write_left_tracks(tracks,stamp);
    ++frames;
    if (vio.initialized()) {
      const auto state = vio.get_state();
      if (std::abs(state->timestamp-stamp) < 0.000001 && state->timestamp > last_stamp) {
        poses << state->timestamp;
        for (const auto value : {state->imu->pos(),state->imu->vel(),state->imu->bias_g(),state->imu->bias_a()})
          for (int j = 0; j < 3; ++j) poses << ',' << value(j);
        const auto q = state->imu->quat();
        for (int j = 0; j < 4; ++j) poses << ',' << q(j);
        poses << ',' << vio.get_good_features_MSCKF().size() << '\n';
        last_stamp = state->timestamp;
        ++states;
      }
    }
    if (frames % 300 == 0) {
      std::cerr << "progress frames=" << frames << " poses=" << states << " omitted_pixels=" << omitted_pixels << " stamp="
                << std::fixed << std::setprecision(6) << stamp << '\n';
      poses.flush();
      tracks.flush();
    }
  }
  std::cerr << "completed frames=" << frames << " poses=" << states << " omitted_pixels=" << omitted_pixels << '\n';
  poses.close();
  tracks.close();
  if (!poses || !tracks) return 6;
  return 0;
}
