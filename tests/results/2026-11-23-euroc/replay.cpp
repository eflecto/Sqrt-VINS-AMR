#include "core/VioManager.h"
#include "state/State.h"
#include "utils/print.h"
#include "utils/sensor_data.h"
#include <opencv2/imgcodecs.hpp>
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>
namespace fs = std::filesystem;
using Ns = long long;
struct Image { Ns t; std::string name; };
struct Imu { Ns t; ov_core::ImuData sample; };
static void check(bool ok,const std::string& why) { if (!ok) throw std::runtime_error(why); }
static std::istringstream columns(std::string line) {
  std::replace(line.begin(),line.end(),',',' '); return std::istringstream(line);
}
static std::vector<Image> frames(const fs::path& csv) {
  std::ifstream in(csv); check(in.good(),csv.string()); std::vector<Image> v;
  for(std::string s; std::getline(in,s);) {
    if(s.empty()||s[0]=='#') continue;
    Image f; auto row=columns(s);
    check(bool(row>>f.t>>f.name) && (v.empty()||f.t>v.back().t),"bad frame"); v.push_back(f);
  }
  check(!v.empty(),"empty camera"); return v;
}
int main(int argc,char** argv) { try {
  static_assert(sizeof(DataType)==4);
  check(argc==3,"usage: replay cfg mav0"); const fs::path root=argv[2];
  const char* solver=std::getenv("EUROC_SOLVER");
  check(solver&&(std::string(solver)=="qr"||std::string(solver)=="baseline"),"invalid solver");
  check(!fs::exists("poses.csv"),"run directory already used");
  cv::setNumThreads(1); cv::setRNGSeed(0); std::srand(0);
  auto left=frames(root/"cam0/data.csv"), right=frames(root/"cam1/data.csv");
  std::vector<Image> paired_left,paired_right;
  size_t l=0,r=0;
  while(l<left.size()&&r<right.size()) {
    if(left[l].t<right[r].t) {++l;continue;}
    if(right[r].t<left[l].t) {++r;continue;}
    paired_left.push_back(left[l++]); paired_right.push_back(right[r++]);
  }
  check(!paired_left.empty(),"no stereo timestamps in common");
  std::ofstream("stereo_counts.txt")<<left.size()<<' '<<right.size()<<' '<<paired_left.size()<<'\n';
  left.swap(paired_left);right.swap(paired_right);
  const Ns epoch=left.front().t/1000000000LL*1000000000LL;
  std::ifstream input(root/"imu0/data.csv"); check(input.good(),"IMU list");
  std::vector<Imu> imu;
  for(std::string s;std::getline(input,s);) {
    if(s.empty()||s[0]=='#')continue;
    Imu m; auto r=columns(s); r>>m.t;
    for(int j=0;j<3;j++)r>>m.sample.wm(j);
    for(int j=0;j<3;j++)r>>m.sample.am(j);
    check(bool(r)&&(imu.empty()||m.t>imu.back().t),"bad IMU row");
    m.sample.timestamp=(m.t-epoch)*1e-9; imu.push_back(m);
  }
  check(imu.size()>2,"insufficient IMU data");
  auto parser=std::make_shared<ov_core::YamlParser>(argv[1]);
  ov_core::Printer::setPrintLevel("INFO"); ov_srvins::VioManagerOptions options;
  options.print_and_load(parser); check(parser->successful(),"invalid config");
  check(options.state_options.num_cameras==2 && options.use_stereo,"stereo config required");
  options.use_multi_threading_subs=false; options.use_multi_threading_pubs=false;
  const Ns shift=std::llround(options.calib_camimu_dt*1e9);
  auto vio=std::make_shared<ov_srvins::VioManager>(options);
  std::ofstream poses("poses.csv"); poses<<"sensor_ns,px,py,pz\n"<<std::setprecision(17);
  size_t next=0,processed=0,count=0; Ns first=0,last=0; double prev=-1;
  for(size_t i=0;i<left.size();i++) {
    auto f=left[i]; check(f.t==right[i].t,"stereo timestamp mismatch");
    Ns target=f.t+shift;
    if(target<imu.front().t||target>=imu.back().t) continue;
    if(!processed)first=target;
    last=target;
    // select_imu_readings closes the interval on a strictly later IMU sample,
    // including when one measurement has exactly the camera timestamp.
    while(next<imu.size()&&(next==0||imu[next-1].t<=target)) vio->feed_measurement_imu(imu[next++].sample);
    check(imu[next-1].t>target,"IMU interval has no closing sample");
    ov_core::CameraData c; c.timestamp=(f.t-epoch)*1e-9; c.sensor_ids={0,1};
    for(int k=0;k<2;k++) {
      const auto path=k==0?root/"cam0/data"/f.name:root/"cam1/data"/right[i].name;
      auto frame=cv::imread(path.string(),cv::IMREAD_UNCHANGED);
      check(!frame.empty()&&frame.type()==CV_8UC1,"image "+path.string());
      c.images.push_back(frame); c.masks.push_back(cv::Mat::zeros(frame.size(),CV_8UC1));
    }
    vio->feed_measurement_camera(c); processed++;
    auto st=vio->get_state();
    if(vio->initialized()&&st->timestamp!=prev) {
      if(!count) std::ofstream("init_frame_ns.txt")<<target<<'\n';
      const auto& x=st->imu->value();check(x.allFinite(),"non-finite state");
      Ns t=epoch+std::llround((st->timestamp+double(st->calib_dt_CAMtoIMU->value()(0)))*1e9);
      poses<<t<<','<<x(4)<<','<<x(5)<<','<<x(6)<<'\n'; prev=st->timestamp; count++;
    }
    if(processed%100==0){ poses.flush(); std::cout<<"REPLAY "<<processed<<"/"<<left.size()<<" poses="<<count<<std::endl; }
  }
  poses.close(); check(poses.good(),"writing poses");
  std::ofstream("coverage.txt")<<first<<" "<<last<<" "<<processed<<" "<<count<<" "<<left.size()<<"\n";
  return count?0:2;
} catch(const std::exception& e) {std::cerr<<"replay error "<<e.what()<<std::endl;return 1;} }

