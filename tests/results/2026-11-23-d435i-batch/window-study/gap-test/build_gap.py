from pathlib import Path
import subprocess,shlex
ws=Path.home()/'sqrtvins_ws'
src=(ws/'src/sqrtVINS/ov_srvins/src/state/Propagator.cpp').read_text()
beg=src.index('void Propagator::predict_and_compute')
body=src.index('{',beg);decl=src[beg:body]
print(decl)
sym=next(l.split()[-1] for l in subprocess.check_output(['nm','-D',str(ws/'build/ov_srvins/libov_srvins_lib.so')],text=True).splitlines() if 'Propagator19predict_and_compute' in l and ' T ' in l)
cpp='#include "state/Propagator.h"\n#include <dlfcn.h>\n#include <cstdlib>\nusing namespace ov_srvins;\nusing namespace ov_core;\n'+decl+'''{
 using Matrix=Eigen::Matrix<DataType,15,15>;
 using Function=void(*)(Propagator*,std::shared_ptr<State>,const ov_core::ImuData&,const ov_core::ImuData&,Matrix&,Matrix&);
 static const auto original=reinterpret_cast<Function>(dlsym(RTLD_NEXT,"SYMBOL"));
 if (!original) std::abort();
 original(this,state,data_minus,data_plus,F,Qd);
 const double dt=data_plus.timestamp-data_minus.timestamp;
 if(dt<=0.025) return;
 static const double rate=std::atof(std::getenv("GAP_GYRO")), accel=std::atof(std::getenv("GAP_ACCEL"));
 double q=dt*dt*rate*rate, v=dt*dt*accel*accel;
 for(int i=0;i<3;i++){
   Qd(i,i)+=q;
   Qd(i+3,i+3)+=v*dt*dt/4;
   Qd(i+6,i+6)+=v;
   Qd(i+3,i+6)+=v*dt/2;
   Qd(i+6,i+3)+=v*dt/2;
 }
 fprintf(stderr,"gap noise %.6f %.4f %.4f\\n",dt,dt*rate,dt*accel);
}
'''.replace('SYMBOL',sym)
Path('gap.cpp').write_text(cpp)
flags=(ws/'build/ov_srvins/CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-shared','-fPIC','-O1']; 
for pre in ['CXX_DEFINES =','CXX_INCLUDES =']:args+=shlex.split(next(l.split(' = ',1)[1] for l in flags if l.startswith(pre)))
subprocess.run(args+['gap.cpp','-ldl','-o','gap.so'],check=True)
