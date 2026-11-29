"""Build an isolated same-binary A/B replay against the Pi's installed sqrtVINS."""
import os, re, shlex, shutil, subprocess, sys
from pathlib import Path
here=Path(__file__).resolve().parent
ws=Path.home()/'sqrtvins_ws'
src=ws/'src/sqrtVINS'
build=ws/'build/ov_srvins'
os.chdir(build)
def compile_(file,target):
    flags=(build/'CMakeFiles'/f'{target}.dir/flags.make').read_text()
    args=[]
    for key in ('CXX_DEFINES','CXX_INCLUDES','CXX_FLAGS'):
        args+=shlex.split(re.search('^'+key+r' = (.*)$',flags,re.M)[1])
    obj=here/(file+'.o')
    subprocess.run(['c++',*args,'-g0','-I'+str(src/'ov_srvins/src/state'),'-I'+str(src/'ov_srvins/src/initializer'),'-c',here/file,'-o',obj],check=True)
    return str(obj)
def link(target,out,sub,extra=()):
    line=(build/'CMakeFiles'/f'{target}.dir/link.txt').read_text()
    cmd=shlex.split(line)
    for tail,path in sub.items():
        ids=[i for i,x in enumerate(cmd) if x.endswith(tail)]
        assert len(ids)==1,(ids,tail)
        cmd[ids[0]]=path
    cmd[cmd.index('-o')+1]=str(here/out)
    subprocess.run([*cmd,*extra],check=True)
config=here/'config'
shutil.copytree(src/'config/euroc_mav',config,dirs_exist_ok=True)
c=config/'estimator_config.yaml'
s=c.read_text()
for key,value in {'init_dyn_use':'true','init_window_time':'1.0','record_init_pose':'false','record_init_timing':'false','calib_cam_timeoffset':'false','calib_cam_extrinsics':'false','calib_cam_intrinsics':'false'}.items():
    s,n=re.subn('^'+key+r':.*$',key+': '+value,s,flags=re.M)
    assert n==1,key
c.write_text(s)
s=(src/'ov_srvins/src/initializer/InertialInitializer.cpp').read_text()
# Exercise dynamic initialization on moving windows. Suppress the static fallback only.
old='init_success = init_static_->initialize(state, prev_static_timestamp_);'
assert s.count(old)==1
(here/'InertialInitializer.cpp').write_text(s.replace(old,'init_success = false;'))
s=(src/'ov_srvins/src/state/StateHelper.cpp').read_text()
i=s.index('  MatX UH_T',s.index('void StateHelper::iterative_update_llt'))
j=s.index('  // First downdate',i)
base=s[i:j].replace('  VecX dx_xkp1_minus_x0;','').replace('  MatX S =','  S =')
replacement='''  VecX dx_xkp1_minus_x0;
  MatX S;
  const MatX h = H_big_new.triangularView<Eigen::Lower>();
  if (std::string(std::getenv("EUROC_SOLVER"))=="qr") {
    dx_xkp1_minus_x0 = euroc_qr(h, state->U_, r_big_new);
  } else {
'''+base+'''  }
  euroc_audit(h, state->U_, r_big_new, S, dx_xkp1_minus_x0);
'''
s=s[:i]+replacement+s[j:]
i=s.index('using namespace ov_core;')
s=s[:i]+'''Eigen::VectorXf euroc_qr(const Eigen::MatrixXf&, const Eigen::MatrixXf&, const Eigen::VectorXf&);
void euroc_audit(const Eigen::MatrixXf&, const Eigen::MatrixXf&, const Eigen::VectorXf&, const Eigen::MatrixXf&, const Eigen::VectorXf&);
'''+s[i:]
(here/'StateHelper.cpp').write_text(s)
target='ov_srvins_lib'
objects={}
if '--runner-only' not in sys.argv:
    for name in ['StateHelper.cpp','InertialInitializer.cpp']:
        objects[name+'.o']=compile_(name,target)
    step=compile_('step.cpp',target)
    link(target,'libov_srvins_lib.so',objects,[step])
obj=compile_('replay.cpp',target)
link('run_subscribe_msckf','replay',{'run_subscribe_msckf.cpp.o':obj,'libov_srvins_lib.so':str(here/'libov_srvins_lib.so')})

