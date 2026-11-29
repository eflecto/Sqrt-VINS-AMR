from pathlib import Path
import subprocess,shlex
orig=Path('gap.cpp').read_text()
needle='if(dt<=0.025) return;'
assert needle in orig
new='''if(dt<=0.025){
   static const double rs=std::atof(std::getenv("SAT_ANGLE"));
   // A clipped gyro gives a lower bound on rotation. Leave the recorded mean
   // intact and allow stereo constraints to correct the affected uncertainty.
   if(rs>0){
     for(int i=0;i<3;i++){
       if(std::max(std::abs(data_minus.wm(i)),std::abs(data_plus.wm(i)))>16.93){
         Qd(i,i)+=rs*rs;
         fprintf(stderr,"gyro range: %.9f axis %d std %.5f\\n",data_minus.timestamp,i,rs);
       }
     }
   }
   return;
 }'''
Path('saturation.cpp').write_text(orig.replace(needle,new))
ws=Path.home()/'sqrtvins_ws'
flags=(ws/'build/ov_srvins/CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-shared','-fPIC','-O1']
for pre in ['CXX_DEFINES =','CXX_INCLUDES =']:args+=shlex.split(next(l.split(' = ',1)[1] for l in flags if l.startswith(pre)))
subprocess.run(args+['saturation.cpp','-ldl','-o','saturation.so'],check=True)

