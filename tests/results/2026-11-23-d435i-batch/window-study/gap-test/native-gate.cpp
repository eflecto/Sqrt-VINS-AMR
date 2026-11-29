#include "core/VioManager.h"
#include "state/State.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <dlfcn.h>
#include <mutex>
#include <unordered_map>

namespace {
using ov_srvins::VioManager;
std::mutex history_mutex;
std::unordered_map<const VioManager*,std::deque<double>> history;
}
void ov_srvins::VioManager::feed_measurement_imu(const ov_core::ImuData& measurement) {
  using Function=void(*)(VioManager*,const ov_core::ImuData&);
  static const auto real=reinterpret_cast<Function>(dlsym(RTLD_NEXT,"_ZN9ov_srvins10VioManager20feed_measurement_imuERKN7ov_core7ImuDataE"));
  if(!real) std::abort();
  real(this,measurement);
  std::lock_guard<std::mutex> lock(history_mutex);
  auto& samples=history[this];
  const double t=measurement.timestamp;
  if(!samples.empty() && t<samples.back()-20) samples.clear();
  if(samples.empty() || t>samples.back()) samples.push_back(t);
  else {
    const auto it=std::lower_bound(samples.begin(),samples.end(),t);
    if(it==samples.end() || *it!=t) samples.insert(it,t);
  }
  while(samples.size()>2 && samples[1]<samples.back()-20.0) samples.pop_front();
}
void ov_srvins::VioManager::track_image_and_update(const ov_core::CameraData& measurement) {
  using Function=void(*)(VioManager*,const ov_core::CameraData&);
  static const auto real=reinterpret_cast<Function>(dlsym(RTLD_NEXT,"_ZN9ov_srvins10VioManager22track_image_and_updateERKN7ov_core10CameraDataE"));
  if(!real) std::abort();
  const double t=measurement.timestamp+get_state()->calib_dt_CAMtoIMU->value()(0);
  bool accepted=false;
  {
    std::lock_guard<std::mutex> lock(history_mutex);
    auto& samples=history[this];
    auto next=std::lower_bound(samples.begin(),samples.end(),t);
    if(next!=samples.begin() && next!=samples.end()) accepted=*next-*std::prev(next)<=0.025;
  }
  if(accepted) real(this,measurement);
  else std::fprintf(stderr,"imu gap: withheld stereo frame %.9f\n",measurement.timestamp);
}

