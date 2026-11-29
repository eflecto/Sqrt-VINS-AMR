from pathlib import Path
import subprocess,shlex
ws=Path.home()/'sqrtvins_ws';build=ws/'build/ov_srvins'
sym=next(l.split()[-1] for l in subprocess.check_output(['nm','-D',str(build/'libov_srvins_lib.so')],text=True).splitlines() if 'StaticInitializer10initialize' in l and ' T ' in l)
p=Path('trace.cpp');p.write_text(p.read_text().replace('SYMBOL',sym))
flags=(build/'CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-fPIC','-O1','-shared']
for k in ['CXX_DEFINES =','CXX_INCLUDES =']:args+=shlex.split(next(l.split(' = ',1)[1] for l in flags if l.startswith(k)))
subprocess.run(args+['trace.cpp','-ldl','-o','trace.so'],check=True)
