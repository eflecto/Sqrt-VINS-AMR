"""Scientific slide from measured Pi logs. No inference runs on this computer."""
import argparse,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

HERE=Path(__file__).resolve().parent
DATA=HERE.parents[2]/'tests/results/2026-11-21-runtime/raw'
INK,MUTED,RULE='#19242a','#46535a','#bac6c8'
COLORS=['#9d4027','#868f93','#51a5a3','#006f73']

def render(language='ru'):
    english=language=='en'
    def tr(ru,en):return en if english else ru
    for n in ('Montserrat-SemiBold.ttf','Montserrat-SemiBoldItalic.ttf'):
        font_manager.fontManager.addfont(HERE/'fonts/montserrat'/n)
    plt.rcParams.update({'font.family':'Montserrat','font.weight':'semibold',
        'axes.labelweight':'semibold','text.color':INK,'xtick.color':MUTED,'ytick.color':INK,
        'pdf.fonttype':42,'svg.fonttype':'path','mathtext.fontset':'custom',
        'mathtext.rm':'Montserrat:weight=semibold','mathtext.it':'Montserrat:style=italic:weight=semibold',
        'mathtext.fallback':'stixsans'})
    measured={r['variant']:r for r in json.loads((DATA/'runtime-summary.json').read_text())}
    arm=json.loads((DATA/'arm-summary.json').read_text())
    entries=[measured[k] for k in ('ort-t2-fp32','ort-t3-fp32','ncnn-t2-fp16')]+[arm]
    latency=np.array([r['median_ms'] for r in entries]);p95=np.array([r['p95_ms'] for r in entries])
    runs=json.loads((DATA/'replay/summary.json').read_text())
    prefixes=['ort-t2','ort-t3','ncnn-t2','arm-tNone']
    fps=[];repeats=[]
    for prefix in prefixes:
        r=[r for r in runs if r['name'].startswith(prefix+'-full')]
        assert len(r)==2 and all(v['tracking_frames']==105 for v in r)
        assert all(v['transitions']==[[0,'SEARCHING'],[15,'TRACKING'],[120,'LOST']] for v in r)
        fps.append(sum(v['tracking_frames'] for v in r)/sum(v['tracking_s'] for v in r))
        repeats.append([v['tracking_fps'] for v in r])
    fps=np.array(fps)
    fig=plt.figure(figsize=(12.8,7.2),facecolor='white')
    def text(x,y,s,size,color=INK,**kw):
        return fig.text(x/1280,1-y/720,s,va='top',color=color,fontsize=size*.72,**kw)
    def rule(y):
        fig.add_artist(plt.Line2D([.05,.95],[1-y/720]*2,transform=fig.transFigure,color=RULE,lw=.7))
    def axes(x,y,w,h):return fig.add_axes([x/1280,1-(y+h)/720,w/1280,h/720])
    def dec(v):return f'{v:.1f}'.replace('.',tr(',','.'))
    text(64,25,tr('Выбор рантайма YOLO26n на Raspberry Pi 5',
        'YOLO26n runtime comparison on Raspberry Pi 5'),34)
    text(64,77,tr('CPU 2,4 ГГц, performance, охлаждение. Вход 640 × 640, batch 1. Запись MSMPT S2.',
        '2.4 GHz CPU, performance governor, cooling. 640 × 640 input, batch 1. MSMPT S2.'),17,MUTED)
    rule(110)
    text(64,130,tr('(a) Задержка детектора','(a) Detector latency'),23)
    text(678,130,tr('(b) Скорость YOLO + KCF','(b) YOLO + KCF throughput'),23)
    text(64,168,tr('31 кадр × 2 повтора. Медиана и 95-й процентиль.',
        '31 frames × 2 runs. Median and 95th percentile.'),15,MUTED)
    text(678,168,tr('Кадры 15–119. Два повтора по 105 кадров.',
        'Frames 15–119. Two runs of 105 frames each.'),15,MUTED)
    names=tr(['ORT FP32\n2 потока','ORT FP32\n3 потока','NCNN FP16\n2 потока','Arm Runtime*'],
        ['ORT FP32\n2 threads','ORT FP32\n3 threads','NCNN FP16\n2 threads','Arm Runtime*'])
    y=np.arange(4)[::-1]
    left=axes(225,210,345,230);right=axes(848,210,340,230)
    for ax,values,limit in ((left,latency,280),(right,fps,25)):
        ax.barh(y,values,height=.45,color=COLORS,zorder=3)
        ax.set_yticks(y,names,fontsize=10.6)
        ax.tick_params(axis='y',length=0,pad=11)
        ax.tick_params(axis='x',labelsize=10,length=3,color=RULE)
        ax.set_xlim(0,limit);ax.set_ylim(-.55,3.55)
        ax.set_axisbelow(True);ax.grid(axis='x',color='#dce2e3',lw=.65)
        for spine in ('top','left','right'):ax.spines[spine].set_visible(False)
        ax.spines['bottom'].set_color(RULE)
        for yy,value,c in zip(y,values,COLORS):
            ax.text(value+limit*.025,yy,dec(value),va='center',color=c,fontsize=12)
    left.set_xticks([0,50,100,150,200,250])
    right.set_xticks([0,5,10,15,20,25])
    for yy,m,q in zip(y,latency,p95):
        left.plot([m,q],[yy,yy],color=INK,lw=1.1,zorder=4)
        left.plot(q,yy,marker='|',color=INK,ms=9,zorder=5)
    for yy,rr in zip(y,repeats):
        right.plot(rr,[yy]*2,'o',ms=3.8,mfc='white',mec=INK,mew=.7,zorder=4)
    text(225,470,tr('Время, мс. Без подготовки входного тензора.',
        'Time, ms. Input tensor preparation excluded.'),14,MUTED)
    text(848,470,tr('Кадры/с. Точки обозначают повторы.',
        'Frames/s. Dots indicate individual runs.'),14,MUTED)
    rule(507)
    det_ratio=f'{latency[0]/latency[-1]:.2f}'.replace('.',tr('{,}','.'))
    track_ratio=f'{fps[-1]/fps[0]:.2f}'.replace('.',tr('{,}','.'))
    text(64,524,r'$S_{\rm det}=T_{\rm ORT}/T_{\rm Arm}='+det_ratio+'$',25)
    text(678,524,r'$S_{\rm track}=f_{\rm Arm}/f_{\rm ORT}='+track_ratio+'$',25)
    text(64,567,tr('T — медиана инференса с выходным адаптером.',
        'T: median inference time including the output adapter.'),15,MUTED)
    text(64,591,tr('S — ускорение относительно ORT на двух потоках.',
        'S: speedup relative to ORT with two threads.'),15,MUTED)
    text(678,565,tr(r'$f=N/\sum_i t_i$,  N — число кадров TRACKING,',
        r'$f=N/\sum_i t_i$,  N: number of TRACKING frames,'),15,MUTED)
    text(678,591,tr(r'$t_i$ — время обработки кадра i, с.',
        r'$t_i$: processing time for frame i, in seconds.'),15,MUTED)
    note=text(64,628,tr('* Arm использует другую голову и NMS. Точность по разметке ещё не измерена.',
        '* Arm uses a different head and NMS. Accuracy against ground truth has not been evaluated.'),15)
    note.set_url('https://github.com/arm/Optimized-Runtimes/tree/main/yolo26-raspberry-pi-5')
    text(64,696,tr('Измерения на Pi 5, 21.11.2026. Нагрузка VIO не включена. Данные: tests/results/2026-11-21-runtime.',
        'Measurements on Pi 5, 21 Nov 2026. No concurrent VIO workload. Data: tests/results/2026-11-21-runtime.'),12,MUTED)
    output=HERE/'en/sirius-yolo-runtime-comparison-en' if english else HERE/'sirius-yolo-runtime-comparison'
    output.parent.mkdir(parents=True,exist_ok=True)
    for ext in ('.png','.pdf','.svg'):
        fig.savefig(output.with_suffix(ext),dpi=220,facecolor='white')
    plt.close(fig)
    (DATA.parent/'slide-values.json').write_text(json.dumps({'latency_ms':latency.tolist(),'p95_ms':p95.tolist(),
        'tracking_fps':fps.tolist(),'detection_speedup':latency[0]/latency[-1],'tracking_speedup':fps[-1]/fps[0]},indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language',choices=('ru','en'),default='ru')
    render(parser.parse_args().language)
