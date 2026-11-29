#include "hong-vio.hpp"
#include "core/VioManager.h"
#include "core/VioManagerOptions.h"
#include "state/State.h"
#include "utils/opencv_yaml_parse.h"
#include <fstream>
#include <iomanip>
#include <stdexcept>
#include <opencv2/core.hpp>
using namespace ov_srvins;
static void take(std::ifstream& in, void* ptr, size_t n) {
  if (!in.read(static_cast<char*>(ptr),n)) throw std::runtime_error("truncated input");
}
int main(int argc,char** argv) {
  if(argc!=4) return 2;
  auto parser=std::make_shared<ov_core::YamlParser>(argv[1]);
  VioManagerOptions options; options.print_and_load(parser);
  if(!parser->successful())return 3;
  options.use_multi_threading_subs=false;
  cv::setRNGSeed(42);
  ov_core::Printer::setPrintLevel("WARNING");
  nav_sqrt::HongVio vio(options);
  std::ifstream in(argv[2],std::ios::binary);
  std::ofstream out(argv[3]);
  if(!in||!out)return 4;
  out<<"stamp_s,x,y,z,vx,vy,vz,bgx,bgy,bgz,bax,bay,baz,msckf_points\n"<<std::setprecision(16);
  char mode;
  while(in.get(mode)){
    double t;take(in,&t,sizeof(t));
    if(mode=='I'){
      double val[6];take(in,val,sizeof(val));
      ov_core::ImuData imu;imu.timestamp=t;
      imu.wm<<val[0],val[1],val[2];imu.am<<val[3],val[4],val[5];
      vio.feed_measurement_imu(imu);
    } else if(mode=='C'){
      ov_core::CameraData cam;cam.timestamp=t;cam.sensor_ids={0,1};
      for(int i=0;i<2;i++){cv::Mat im(480,640,CV_8UC1);take(in,im.data,im.total());cam.images.push_back(im);cam.masks.push_back(cv::Mat::zeros(480,640,CV_8UC1));}
      vio.feed_measurement_camera(cam);
      if(vio.initialized()){
        const auto st=vio.get_state();out<<st->timestamp;
        for(auto v:{st->imu->pos(),st->imu->vel(),st->imu->bias_g(),st->imu->bias_a()})
          for(int k=0;k<3;++k)out<<','<<v(k);
        out<<','<<vio.get_good_features_MSCKF().size()<<'\n';
      }
    } else {return 5;}
  }
  std::cout << std::setprecision(17) << "FINAL_HONG " << vio.selected_time() << " " << vio.selected_window() << std::endl;
  return 0;
}
