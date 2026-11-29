#include "initializer/static/StaticInitializer.h"
#include <dlfcn.h>
#include <cstdio>
#include <cstdlib>
#include <cmath>
#include <algorithm>
#include "state/State.h"
bool ov_srvins::StaticInitializer::initialize(std::shared_ptr<State> state,double last_static_timestamp){
  using Function=bool(*)(StaticInitializer*,std::shared_ptr<State>,double);
  static const auto real=reinterpret_cast<Function>(dlsym(RTLD_NEXT,"_ZN9ov_srvins17StaticInitializer10initializeESt10shared_ptrINS_5StateEEd"));
  if(!real) std::abort();
  const bool success=real(this,state,last_static_timestamp);
  if(success){
    size_t n=0;double first=0,last=0,sumw=0,suma=0,maxw=0,maxgap=0;
    for(const auto& data:*imu_data_){
      if(data.timestamp>last_static_timestamp)continue;
      if(n==0)first=data.timestamp;else maxgap=std::max(maxgap,data.timestamp-last);
      last=data.timestamp;++n;
      const double w=data.wm.norm(),a=data.am.norm();
      sumw+=w;suma+=a;maxw=std::max(maxw,w);
    }
    fprintf(stderr,"STATIC_SUCCESS n=%zu first=%.9f last=%.9f span=%.9f maxgap=%.6f mean_gyro_norm=%.6f peak_gyro_norm=%.6f mean_accel_norm=%.6f bg=%.8f,%.8f,%.8f ba=%.8f,%.8f,%.8f\n",
      n,first,last,last-first,maxgap,sumw/n,maxw,suma/n,
      (double)state->imu->bias_g()(0),(double)state->imu->bias_g()(1),(double)state->imu->bias_g()(2),
      (double)state->imu->bias_a()(0),(double)state->imu->bias_a()(1),(double)state->imu->bias_a()(2));
  }
  return success;
}
