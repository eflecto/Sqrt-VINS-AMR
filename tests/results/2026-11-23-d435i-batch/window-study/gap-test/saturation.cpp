#include "state/Propagator.h"
#include <dlfcn.h>
#include <cstdlib>
using namespace ov_srvins;
using namespace ov_core;
void Propagator::predict_and_compute(std::shared_ptr<State> state,
                                     const ov_core::ImuData &data_minus,
                                     const ov_core::ImuData &data_plus,
                                     Eigen::Matrix<DataType, 15, 15> &F,
                                     Eigen::Matrix<DataType, 15, 15> &Qd) {
 using Matrix=Eigen::Matrix<DataType,15,15>;
 using Function=void(*)(Propagator*,std::shared_ptr<State>,const ov_core::ImuData&,const ov_core::ImuData&,Matrix&,Matrix&);
 static const auto original=reinterpret_cast<Function>(dlsym(RTLD_NEXT,"_ZN9ov_srvins10Propagator19predict_and_computeESt10shared_ptrINS_5StateEERKN7ov_core7ImuDataES7_RN5Eigen6MatrixIfLi15ELi15ELi0ELi15ELi15EEESB_"));
 if (!original) std::abort();
 original(this,state,data_minus,data_plus,F,Qd);
 const double dt=data_plus.timestamp-data_minus.timestamp;
 if(dt<=0.025){
   static const double rs=std::atof(std::getenv("SAT_ANGLE"));
   // A clipped gyro gives a lower bound on rotation. Leave the recorded mean
   // intact and allow stereo constraints to correct the affected uncertainty.
   if(rs>0){
     for(int i=0;i<3;i++){
       if(std::max(std::abs(data_minus.wm(i)),std::abs(data_plus.wm(i)))>16.93){
         Qd(i,i)+=rs*rs;
         fprintf(stderr,"gyro range: %.9f axis %d std %.5f\n",data_minus.timestamp,i,rs);
       }
     }
   }
   return;
 }
 static const double rate=std::atof(std::getenv("GAP_GYRO")), accel=std::atof(std::getenv("GAP_ACCEL"));
 double q=dt*dt*rate*rate, v=dt*dt*accel*accel;
 for(int i=0;i<3;i++){
   Qd(i,i)+=q;
   Qd(i+3,i+3)+=v*dt*dt/4;
   Qd(i+6,i+6)+=v;
   Qd(i+3,i+6)+=v*dt/2;
   Qd(i+6,i+3)+=v*dt/2;
 }
 fprintf(stderr,"gap noise %.6f %.4f %.4f\n",dt,dt*rate,dt*accel);
}
