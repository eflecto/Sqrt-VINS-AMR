from pathlib import Path
import subprocess,shlex
ws=Path.home()/'sqrtvins_ws'; build=ws/'build/ov_srvins'; dest=Path.cwd()
flags=(build/'CMakeFiles/run_subscribe_msckf.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-O1']
for prefix in ['CXX_DEFINES =','CXX_INCLUDES =']:
 args+=shlex.split(next(line.split(' = ',1)[1] for line in flags if line.startswith(prefix)))
args+=['-c',str(dest/'serial.cpp'),'-o',str(dest/'serial.o')]
subprocess.run(args,check=True)
args=shlex.split((build/'CMakeFiles/run_subscribe_msckf.dir/link.txt').read_text());args[args.index('-o')+1]=str(dest/'serial')
args=[str(dest/'serial.o') if s.endswith('run_subscribe_msckf.cpp.o') else s for s in args]
subprocess.run(args,cwd=build,check=True)

