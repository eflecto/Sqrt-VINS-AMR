"""Serial paired ARM64 timing on one CPU. The output pose hash must reproduce the accuracy study."""
import csv, hashlib, json, os, platform, resource, subprocess, time
from pathlib import Path

root=Path(__file__).resolve().parent
validated=root.parent/'bracketed'
sequences=['V1_01_easy','V1_02_medium','V1_03_difficult']
orders=[('baseline','qr'),('qr','baseline'),('qr','baseline'),('baseline','qr')]
output=root/'measurements'
output.mkdir(exist_ok=False)
os.sched_setaffinity(0,{2})
env=dict(os.environ,LD_LIBRARY_PATH=str(root)+':'+os.environ.get('LD_LIBRARY_PATH',''),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
linked=subprocess.check_output(['ldd',root/'timed-replay'],env=env,text=True)
assert str(root/'libov_srvins_lib.so') in linked
(root/'linked.txt').write_text(linked)
def temperature():
    return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text())/1000
def clock_mhz():
    return int(Path('/sys/devices/system/cpu/cpu2/cpufreq/scaling_cur_freq').read_text())/1000
def cpu():
    child=resource.getrusage(resource.RUSAGE_CHILDREN)
    return child.ru_utime+child.ru_stime
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
with (root/'times.csv').open('x',newline='') as f:
    table=csv.writer(f)
    table.writerow('seq pair order mode frame_count pose_count solver_calls first_kernel_us kernel_total_ms first_pose_wall_s replay_wall_s process_wall_s process_cpu_s temp_start_c temp_end_c mhz_start mhz_end pose_hash_matches'.split())
    f.flush()
    for seq_idx,seq in enumerate(sequences):
        dataset=root.parent/'datasets'/seq/'mav0'
        # Warm both camera streams and metadata; alternate direction within each sequence.
        for camera in ('cam0','cam1'):
            for p in sorted((dataset/camera/'data').glob('*.png')):
                with p.open('rb') as img:
                    while img.read(1024*1024):pass
        for pair,order in enumerate(orders,1):
            if seq_idx%2:order=order[::-1]
            for slot,mode in enumerate(order,1):
                case=output/f'{seq}.{pair}.{slot}.{mode}';case.mkdir()
                t0=temperature();hz=clock_mhz();cpu0=cpu();tic=time.perf_counter()
                with (case/'stderr.txt').open('wb') as err:
                    p=subprocess.run([root/'timed-replay',validated/'config/estimator_config.yaml',dataset],
                            cwd=case,env=dict(env,EUROC_SOLVER=mode),stdout=subprocess.DEVNULL,stderr=err)
                wall=time.perf_counter()-tic;cpu_s=cpu()-cpu0
                if p.returncode: raise RuntimeError(f'{case}: exit {p.returncode}')
                samples=list(csv.DictReader((case/'steps.csv').open()))
                doses=[int(row['ns']) for row in samples]
                assert doses and all(int(row['dimension'])==45 for row in samples)
                first_pose,frames_time=map(float,(case/'time.txt').read_text().split())
                coverage=list(map(int,(case/'coverage.txt').read_text().split()))
                reference=validated/'runs'/(seq+'-'+mode)
                same=digest(reference/'poses.csv')==digest(case/'poses.csv')
                table.writerow([seq,pair,slot,mode,coverage[2],coverage[3],len(samples),doses[0]/1000,sum(doses)/1e6,first_pose,frames_time,wall,cpu_s,t0,temperature(),hz,clock_mhz(),same])
                f.flush()
                print(seq,pair,slot,mode,round(wall,2),'s','poses_match',same,flush=True)
                if not same: raise RuntimeError('trajectory mismatch: '+str(case))

