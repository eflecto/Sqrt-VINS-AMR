from pathlib import Path
import subprocess,shlex,re
d=Path(__file__).resolve().parent;ws=Path.home()/'sqrtvins_ws'; b=ws/'build/ov_srvins'
sources=ws/'src/sqrtVINS/ov_srvins/src/initializer'
def run(args,base=d):
 print('building',str(args[0]),' '.join(str(x) for x in args if str(x).endswith(('.cpp','.o'))),flush=True)
 subprocess.run([str(a) for a in args],cwd=base,check=True)
run(['c++','-std=c++17','-O2',d/'prepare-core.cpp','-o',d/'policy_patch'])
policy=d/'policy';policy.mkdir(exist_ok=True);(policy/'README.md').touch()
if not (policy/'InertialInitializer.cpp').exists():
 run([d/'policy_patch',ws/'src/sqrtVINS',policy])
dynamic=(sources/'dynamic/DynamicInitializer.cpp').read_text()
i=dynamic.index('bool DynamicInitializer::initialize(');stop=dynamic.index('\n}',i)+2
dynamic=dynamic[:dynamic.index('DynamicInitializer::DynamicInitializer(')]+dynamic[i:stop]+'\n'
marker='  if (!refine_gravity(A, b, x_init, x_refined)) {'
assert dynamic.count(marker)==1
hook=(d/'observation.inc').read_text()
dynamic='#include "hong-api.hpp"\n#include <iomanip>\n'+dynamic.replace(marker,hook+'\n  if (!nav_refine_ok) {')
(d/'dynamic.cpp').write_text(dynamic)
serial=(ws/'laptop-20261123-133234/noise-study-pJWJ/serial.cpp').read_text().replace('#include "core/VioManager.h"','#include "hong-vio.hpp"\n#include "core/VioManager.h"')
serial=serial.replace('VioManager vio(options);','nav_sqrt::HongVio vio(options);')
serial=serial.replace('  return 0;', '  std::cout << std::setprecision(17) << "FINAL_HONG " << vio.selected_time() << " " << vio.selected_window() << std::endl;\n  return 0;')
(d/'serial-hong.cpp').write_text(serial)
flags=(b/'CMakeFiles/run_subscribe_msckf.dir/flags.make').read_text().splitlines()
options=['-std=c++17','-O1','-DNDEBUG','-fPIC','-I'+str(d),'-I'+str(sources),'-I'+str(sources/'dynamic')]
for pre in ['CXX_DEFINES =','CXX_INCLUDES =']:options+=shlex.split(next(line.split(' = ',1)[1] for line in flags if line.startswith(pre)))
objs=[]
for f in [d/'dynamic.cpp',policy/'InertialInitializer.cpp',d/'hong-api.cpp',d/'serial-hong.cpp']:
 o=d/(f.stem+'.o');objs.append(str(o))
 if not o.exists():run(['c++',*options,'-c',f,'-o',o])
link=shlex.split((b/'CMakeFiles/run_subscribe_msckf.dir/link.txt').read_text())
link[link.index('-o')+1]=str(d/'hong-replay')
idx=next(i for i,arg in enumerate(link) if arg.endswith('run_subscribe_msckf.cpp.o'))
link[idx:idx+1]=['-Wl,--export-dynamic',*objs]
run(link,b)
run(['c++','-std=c++17','-O2',d/'test-controller.cpp',d/'hong-api.cpp','-o',d/'test-controller'])
