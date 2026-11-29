import subprocess,shlex
from pathlib import Path
ws=Path.home()/'sqrtvins_ws'
src=ws/'src/sqrtVINS/ov_srvins/src/initializer/static/StaticInitializer.cpp'
s=src.read_text()
marker='  // Calculate the sample variance for the newest window from 1 to 0'
assert marker in s
s=s.replace(marker,'  printf("WINDOW_COUNT %zu %.9f %.9f %.9f\\n", window.size(), window.front().timestamp,window.back().timestamp,last_static_timestamp); fflush(stdout); std::_Exit(0);\n'+marker)
Path('static_trace.cpp').write_text(s)
flags=(ws/'build/ov_srvins/CMakeFiles/ov_srvins_lib.dir/flags.make').read_text().splitlines()
args=['c++','-std=c++17','-fPIC','-shared','-O0','-I'+str(src.parent)]
for pre in ['CXX_DEFINES =','CXX_INCLUDES =']:
 args+=shlex.split(next(line.split(' = ',1)[1] for line in flags if line.startswith(pre)))
subprocess.run(args+['static_trace.cpp','-o','window_probe.so'],check=True)
