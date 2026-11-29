"""Instrument the validated EuRoC binary in a separate directory on the same Pi."""
import os, subprocess, sys
from pathlib import Path

root=Path(__file__).resolve().parent
previous=root.parent/'bracketed'
# Reuse the same compiler/link commands as the accuracy run.
build_prefix=(previous/'build.py').read_text().split("config=here/'config'",1)[0]
scope={'__file__':str(root/'build_timing.py')}
exec(build_prefix,scope)
compile_source,link=scope['compile_'],scope['link']

def change(text,old,new):
    if text.count(old)!=1:raise RuntimeError(f'Unexpected source at {old}')
    return text.replace(old,new)

state=(previous/'StateHelper.cpp').read_text()
upper=state.index('  VecX dx_xkp1_minus_x0;',state.index('void StateHelper::iterative_update_llt'))
lower=state.index('  // First downdate',upper)
body=state[upper:lower]
body=change(body,'  MatX S;\n  const MatX h = H_big_new.triangularView<Eigen::Lower>();','''  static const bool qr = std::string(std::getenv("EUROC_SOLVER")) == "qr";
  const auto tick = std::chrono::steady_clock::now();''')
body=change(body,'if (std::string(std::getenv("EUROC_SOLVER"))=="qr") {','''if (qr) {
    const MatX h = H_big_new.triangularView<Eigen::Lower>();''')
body=change(body,'  S = MatX::Zero','  MatX S = MatX::Zero')
body=change(body,'  euroc_audit(h, state->U_, r_big_new, S, dx_xkp1_minus_x0);','''  const auto stop = std::chrono::steady_clock::now();
  euroc_samples.emplace_back(state_size, std::chrono::duration_cast<std::chrono::nanoseconds>(stop-tick).count());''')
state=state[:upper]+body+state[lower:]
state=change(state,'using namespace ov_core;',r'''#include <chrono>
#include <fstream>
#include <vector>
static std::vector<std::pair<int,long long>> euroc_samples;
void write_euroc_costs() {
  std::ofstream out("steps.csv");
  out << "dimension,ns\n";
  for(auto sample : euroc_samples) out << sample.first << ',' << sample.second << '\n';
}
using namespace ov_core;''')
(root/'StateHelper.cpp').write_text(state)

runner=(previous/'replay.cpp').read_text()
runner=change(runner,'namespace fs = std::filesystem;', '''#include <chrono>
void write_euroc_costs();
using Clock=std::chrono::steady_clock;
namespace fs = std::filesystem;''')
runner=change(runner,'  for(size_t i=0;i<left.size();i++) {','''  auto start = Clock::now();
  auto first_pose_clock = start;
  for(size_t i=0;i<left.size();i++) {''')
runner=change(runner,'if(!count) std::ofstream','if(!count) first_pose_clock=Clock::now();\n      if(!count) std::ofstream')
runner=change(runner,'  poses.close();', '''  auto finish = Clock::now();
  std::ofstream("time.txt") << std::setprecision(17)
    << std::chrono::duration<double>(first_pose_clock-start).count() << " "
    << std::chrono::duration<double>(finish-start).count() << "\\n";
  write_euroc_costs();
  poses.close();''')
runner=change(runner,'setPrintLevel("INFO")','setPrintLevel("SILENT")')
(root/'runner.cpp').write_text(runner)
target='ov_srvins_lib'
state_object=compile_source('StateHelper.cpp',target)
link(target,'libov_srvins_lib.so',{'StateHelper.cpp.o':state_object,'InertialInitializer.cpp.o':str(root.parent/'InertialInitializer.cpp.o')},[str(root.parent/'step.cpp.o')])
runner_object=compile_source('runner.cpp',target)
link('run_subscribe_msckf','timed-replay',{'run_subscribe_msckf.cpp.o':runner_object,'libov_srvins_lib.so':str(root/'libov_srvins_lib.so')})

