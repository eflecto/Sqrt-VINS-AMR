"""Repeat the first eligible operation in its real Eigen views; reject any output mismatch."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess
import numpy as np
root=Path(__file__).resolve().parent
place=root/'inplace';place.mkdir()
validated=root.parent/'bracketed'
scope={'__file__':str(place/'build.py')}
exec((validated/'build.py').read_text().split("config=here/'config'",1)[0],scope)
source=(root/'StateHelper.cpp').read_text()
begin=source.index('  const auto tick = ',source.index('void StateHelper::iterative_update_llt'))
end=source.index('  // First downdate',begin)
native=source[begin:end]
# Keep the same statements, Eigen view strides, matrix products and timer boundaries.
assert 'euroc_samples.emplace_back' in native and 'const auto stop' in native
native=native.split('  euroc_samples.emplace_back')[0]
loop=r'''  std::ofstream observation("inplace.csv");
  observation << "block,method,ns_per_call\n";
  for(int block=-8;block<24;block++) {
    long long ns=0;
    for(int repetition=0;repetition<32;repetition++) {
'''+native+r'''
      ns+=std::chrono::duration_cast<std::chrono::nanoseconds>(stop-tick).count();
      asm volatile("" ::: "memory");
    }
    if(block>=0) observation << block << ',' << (qr?"QR64":"LLT32") << ',' << std::setprecision(17) << ns/32. << '\n';
  }
  observation.close();
  std::ofstream out("dx.bin",std::ios::binary);
  out.write(reinterpret_cast<const char*>(dx_xkp1_minus_x0.data()),dx_xkp1_minus_x0.size()*sizeof(float));
  out.close();std::exit(0);
'''
(place/'StateHelper.cpp').write_text('#include <iomanip>\n'+source[:begin]+loop+source[end:])
obj=scope['compile_']('StateHelper.cpp','ov_srvins_lib')
scope['link']('ov_srvins_lib','libov_srvins_lib.so',{'StateHelper.cpp.o':obj,'InertialInitializer.cpp.o':str(root.parent/'InertialInitializer.cpp.o')},[str(root.parent/'step.cpp.o')])
env=dict(os.environ,LD_LIBRARY_PATH=str(place)+':'+os.environ['LD_LIBRARY_PATH'],OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
assert str(place/'libov_srvins_lib.so') in subprocess.check_output(['ldd',root/'timed-replay'],env=env,text=True)
os.sched_setaffinity(0,{2})
with (root/'inplace.csv').open('x') as table:
    table.write('sequence,repeat,block,method,ns_per_call,exact_components\n')
    for seq in ('V1_01_easy','V1_02_medium','V1_03_difficult'):
        for rep,modes in enumerate([('baseline','qr'),('qr','baseline')],1):
            for mode in modes:
                case=place/f'{seq}.{mode}.{rep}'
                case.mkdir()
                subprocess.run([root/'timed-replay',validated/'config/estimator_config.yaml',root.parent/'datasets'/seq/'mav0'],
                               env=dict(env,EUROC_SOLVER=mode),cwd=case,stdout=subprocess.DEVNULL,check=True)
                ref=np.loadtxt(validated/'runs'/(seq+'-'+mode)/'dx.txt',dtype=np.float32)
                actual=np.fromfile(case/'dx.bin',dtype=np.float32)
                match=np.sum(actual.view(np.uint32)==ref.view(np.uint32))
                print(seq,rep,mode,'matches',match,flush=True)
                assert match==len(ref)==45
                for line in (case/'inplace.csv').read_text().splitlines()[1:]:
                    table.write(f'{seq},{rep},{line},{match}\n')
                table.flush()

