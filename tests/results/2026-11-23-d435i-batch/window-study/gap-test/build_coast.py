from pathlib import Path
import subprocess,shlex
ws=Path.home()/'sqrtvins_ws'; src_path=ws/'src/sqrtVINS/ov_srvins/src/state/Propagator.cpp'; src=src_path.read_text()
prefix=src[:src.index('Propagator::Propagator(')]
method=src[src.index('void Propagator::propagate_and_clone'):]
needle='  std::vector<ov_core::ImuData> prop_data;'
method=method.replace(needle,'  bool unavailable=false;\n'+needle)
needle='    prop_data = select_imu_readings(imu_data_, time0, time1);'
lookup='''    auto it=std::upper_bound(imu_data_.begin(),imu_data_.end(),time0,
          [](double t,const ov_core::ImuData &r){return t<r.timestamp;});
    if(it!=imu_data_.begin())--it;
    for(;it!=imu_data_.end() && it->timestamp<time1;++it){
       auto next=std::next(it);
       if(next==imu_data_.end() || next->timestamp-it->timestamp>0.025){
         unavailable=true;break;
       }
    }
    if(!unavailable) prop_data=select_imu_readings(imu_data_,time0,time1);
    if(prop_data.size()<2 && time1>time0)unavailable=true;'''
assert method.count(needle)==1
method=method.replace(needle,lookup)
needle='  if (prop_data.size() > 1) {'
logic='''  if (unavailable) {
    const DataType dt=time1-time0;
    const DataType rate=static_cast<DataType>(std::atof(std::getenv("GAP_GYRO"))), accel=static_cast<DataType>(std::atof(std::getenv("GAP_ACCEL")));
    auto value=state->imu->value();
    value.template block<3,1>(4,0)+=dt*value.template block<3,1>(7,0).eval();
    state->imu->set_value(value);state->imu->set_fej(value);
    for(int i=0;i<3;i++){
      Phi_summed(i+3,i+6)=dt;
      Qd_summed(i,i)=rate*rate*dt;
      Qd_summed(i+3,i+3)=accel*accel*dt*dt*dt/3;
      Qd_summed(i+3,i+6)=Qd_summed(i+6,i+3)=accel*accel*dt*dt/2;
      Qd_summed(i+6,i+6)=accel*accel*dt;
      Qd_summed(i+9,i+9)=noises_.sigma_wb_2*dt;
      Qd_summed(i+12,i+12)=noises_.sigma_ab_2*dt;
    }
    dt_summed=dt;
    fprintf(stderr,"vision only prediction %.3f dt %.6f\\n",time1,static_cast<double>(dt));
  } else if (prop_data.size() > 1) {'''
method=method.replace(needle,logic,1)
Path('coast.cpp').write_text(prefix+method)
flags=(ws/'build/ov_srvins/CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-shared','-fPIC','-O1','-I'+str(src_path.parent)]
for pre in ['CXX_DEFINES =','CXX_INCLUDES =']:args+=shlex.split(next(l.split(' = ',1)[1] for l in flags if l.startswith(pre)))
subprocess.run(args+['coast.cpp','-o','coast.so'],check=True)

