"""D435i design geometry and published LOWLOC benchmark; no hardware experiment."""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Arc, Circle, Polygon, Rectangle, FancyBboxPatch
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
DATA = ROOT / 'research/papers/sources/lowloc-2026/table-iii.json'
PAPER = 'https://people.cs.gmu.edu/~xiao/papers/falling_short.pdf'
SPEC = 'https://www.realsenseai.com/wp-content/uploads/2025/09/Intel-RealSense-D400-Series-Datasheet-October-2025.pdf'
INK, MUTED, RULE = '#19242a', '#46535a', '#bac6c8'
TEAL, RUST, BLUE = '#006f73', '#9d4027', '#7697aa'


def geometry():
    h, d, H, tilt, rgb, depth = 1.5, 3.0, 1.9, 10.0, 42.0, 58.0
    tan = lambda a: math.tan(math.radians(a))
    return dict(height_m=h, distance_m=d, person_height_m=H,
                tilt_down_deg=tilt, rgb_vertical_fov_deg=rgb,
                depth_hd_vertical_fov_deg=depth,
                centered_tilt_deg=math.degrees((math.atan(h/d)-math.atan((H-h)/d))/2),
                rgb_ground_m=h/tan(tilt+rgb/2),
                depth_ground_m=h/tan(tilt+depth/2),
                rgb_bottom_at_person_m=h-d*tan(tilt+rgb/2),
                rgb_top_at_person_m=h+d*tan(rgb/2-tilt),
                full_body_min_distance_m=max(h/tan(tilt+rgb/2), (H-h)/tan(rgb/2-tilt)))


def render(language='ru'):
    en = language == 'en'
    tr = lambda ru, eng: eng if en else ru
    for name in ('Montserrat-SemiBold.ttf', 'Montserrat-SemiBoldItalic.ttf'):
        font_manager.fontManager.addfont(HERE/'fonts/montserrat'/name)
    plt.rcParams.update({
        'font.family': 'Montserrat', 'font.weight': 'semibold',
        'axes.labelweight': 'semibold', 'text.color': INK,
        'xtick.color': MUTED, 'ytick.color': MUTED,
        'pdf.fonttype': 42, 'svg.fonttype': 'path',
        'mathtext.fontset': 'custom', 'mathtext.rm': 'Montserrat:weight=semibold',
        'mathtext.it': 'DejaVu Sans:style=oblique:weight=600',
        'mathtext.fallback': 'stix',
    })
    data = json.loads(DATA.read_text(encoding='utf-8'))
    g = geometry()
    dec = lambda value, n=2: f'{value:.{n}f}'.replace('.', tr(',', '.'))
    fig = plt.figure(figsize=(12.8, 7.2), facecolor='white')
    def text(x, y, value, size, color=INK, **kw):
        return fig.text(x/1280, 1-y/720, value, va='top', fontsize=size*.72, color=color, **kw)
    def axes(x, y, w, h):
        return fig.add_axes([x/1280, 1-(y+h)/720, w/1280, h/720])
    def rule(y):
        fig.add_artist(plt.Line2D([.05, .95], [1-y/720]*2,
                                  transform=fig.transFigure, color=RULE, lw=.7))
    text(64, 26, tr('D435i: высота 1,50 м, наклон 10° вниз',
                   'D435i: 1.50 m mounting height, 10° downward tilt'), 32)
    text(64, 78, tr('Проектная установка для обзора проводника и окружающей среды.',
                   'Design configuration for observing the leader and surrounding scene.'), 18, MUTED)
    rule(111)
    text(64, 132, tr('(a) Геометрия вертикального обзора',
                    '(a) Vertical field-of-view geometry'), 21)
    text(64, 166, tr('Номинальные углы D435i [2], горизонтальная поверхность.',
                    'Nominal D435i field of view [2], level ground.'), 14.5, MUTED)
    text(756, 132, tr('(b) LOWLOC: локализация по OSM [1]',
                     '(b) LOWLOC: OSM localization [1]'), 20)
    text(756, 166, tr('Три камеры на одной стойке. Результаты авторов.',
                     'Three cameras on one rig. Results reported by the authors.'), 14.1, MUTED)

    ax = axes(64, 192, 640, 320)
    ax.set_xlim(-1.15, 4.85)
    ax.set_ylim(-.4, 2.6)
    ax.set_aspect('equal')
    ax.axis('off')
    h, d, H, tilt = g['height_m'], g['distance_m'], g['person_height_m'], g['tilt_down_deg']
    # Cone footprints are clipped by the ground, but each ray preserves its angle.
    for beta, color, fill, ls in ((58, BLUE, '#edf2f5', '--'), (42, TEAL, '#e2f0ef', '-')):
        xend = 3.15
        ground = h/math.tan(math.radians(tilt+beta/2))
        upper = h+xend*math.tan(math.radians(beta/2-tilt))
        ax.add_patch(Polygon([(0,h),(xend,upper),(xend,0),(ground,0)],
                             closed=True, color=fill, zorder=1))
        ax.plot([0,xend], [h,upper], color=color, ls=ls, lw=1.25, zorder=2)
        ax.plot([0,ground], [h,0], color=color, ls=ls, lw=1.25, zorder=2)
    # Ground, robot and rigid camera mast.
    ax.plot([-.95,4.5], [0,0], color=INK, lw=1)
    ax.add_patch(FancyBboxPatch((-.70,.16),1.02,.22,boxstyle='round,pad=0.01,rounding_size=0.03',
                               fc='#dce3e4', ec=MUTED, lw=1.1,zorder=5))
    for x in (-.50,.13):
        ax.add_patch(Circle((x,.13), .13, fc=INK, ec=INK, zorder=6))
        ax.add_patch(Circle((x,.13), .055, fc='white', ec=MUTED, lw=.6,zorder=7))
    ax.plot([-.07,-.07],[.38,h], color=MUTED, lw=3.1,zorder=4)
    ax.add_patch(FancyBboxPatch((-.21,h-.065),.26,.13,boxstyle='round,pad=0.005,rounding_size=0.025',
                               fc='#d8dfe0',ec=INK,lw=1,zorder=7))
    ax.add_patch(Circle((.025,h),.035,fc=INK,zorder=8))
    ax.text(-.33,h+.20,'D435i',ha='center',fontsize=11.1,color=INK)
    # Optical axis and downward pitch relative to the local horizontal.
    ax.plot([0,1.7],[h,h],color=RULE,lw=.9,ls=':')
    ax.plot([0,d],[h,h-d*math.tan(math.radians(tilt))],color=MUTED,lw=.9,ls='-.')
    ax.add_patch(Arc((0,h),1.7,1.7,theta1=-tilt,theta2=0,color=RUST,lw=1.4))
    ax.annotate(r'$\theta=10^\circ$',xy=(.86,1.41),xytext=(1.28,1.58),
                color=RUST,fontsize=11.2,arrowprops=dict(arrowstyle='-',lw=.8,color=RUST))
    # Person with feet at d and top of head at H.
    person = '#263f47'
    ax.add_patch(Circle((d,H-.115),.115,fc=person,zorder=9))
    ax.add_patch(Polygon([(d-.12,1.63),(d+.12,1.63),(d+.15,1.10),
                         (d+.08,.97),(d-.08,.97),(d-.15,1.10)],fc=person,zorder=9))
    for xs,ys,lw in [([d-.085,d-.16,d-.19],[1.04,.55,.05],7.5),
                     ([d+.085,d+.16,d+.19],[1.04,.55,.05],7.5),
                     ([d-.12,d-.25,d-.27],[1.56,1.26,1.05],5.8),
                     ([d+.12,d+.25,d+.27],[1.56,1.26,1.05],5.8)]:
        ax.plot(xs,ys,color=person,lw=lw,solid_capstyle='round',zorder=9)
    # Dimensions use the ground projection of the optical centre.
    props = dict(arrowstyle='<->',lw=.9,color=MUTED,shrinkA=0,shrinkB=0)
    ax.annotate('',xy=(-.88,0),xytext=(-.88,h),arrowprops=props)
    ax.text(-1.01,h/2,tr('h = 1,50 м','h = 1.50 m'),rotation=90,
            va='center',ha='center',fontsize=10.8)
    ax.plot([0,0],[0,-.29],color=RULE,lw=.8)
    ax.plot([d,d],[0,-.29],color=RULE,lw=.8)
    ax.annotate('',xy=(0,-.29),xytext=(d,-.29),arrowprops=props)
    ax.text(d/2,-.31,tr('d = 3,00 м','d = 3.00 m'),ha='center',va='top',fontsize=11)
    ax.annotate('',xy=(3.55,0),xytext=(3.55,H),arrowprops=props)
    ax.text(3.67,H/2,tr('H = 1,90 м','H = 1.90 m'),rotation=90,
            va='center',ha='center',fontsize=10.7)
    ax.text(1.5,2.27,tr('Глубина: 58°','Depth: 58°'),color=BLUE,fontsize=11.1,rotation=19)
    ax.text(1.45,1.91,'RGB: 42°',color=TEAL,fontsize=11.1,rotation=11)
    for x,color,label,offset in [(g['depth_ground_m'],BLUE,tr('1,85 м','1.85 m'),(-.52,.18)),
                                  (g['rgb_ground_m'],TEAL,tr('2,50 м','2.50 m'),(-.10,.43))]:
        ax.plot(x,0,'o',mfc='white',mec=color,ms=5,zorder=10)
        ax.annotate(label,xy=(x,.02),xytext=(x+offset[0],offset[1]),
                    ha='center',fontsize=10.2,color=color,
                    arrowprops=dict(arrowstyle='-',lw=.7,color=color))

    # Published values, with a zero baseline and no invented 1.50 m interpolation.
    bx = axes(805, 218, 398, 212)
    xs = np.arange(3)
    for offset, model, color in ((-.19,'OrienterNet',RUST),(.19,'OSMLoc',TEAL)):
        vals = data[model]
        bx.bar(xs+offset,vals,width=.32,color=color,label=model,zorder=3)
        for x,y in zip(xs+offset,vals):
            bx.text(x,y+1.6,dec(y),ha='center',fontsize=10,color=color)
    temporal = data['OSMLoc+A+T_context_only']
    bx.plot(xs, temporal, color=MUTED, ls='--', marker='o', ms=4, lw=1.1, zorder=4)
    for x,y in zip(xs,temporal):
        bx.text(x,y+1.6,dec(y),ha='center',fontsize=9.3,color=MUTED)
    bx.text(1,74.3,'OSMLoc + A + T',ha='center',fontsize=9.5,color=MUTED)
    bx.set_xticks(xs,[dec(v) for v in data['height_m']],fontsize=10.8)
    bx.set_yticks([0,20,40,60])
    bx.tick_params(axis='both',labelsize=10.6,length=3,color=RULE)
    bx.set_ylim(0,81);bx.set_xlim(-.58,2.58)
    bx.grid(axis='y',color='#dce2e3',lw=.6)
    bx.set_axisbelow(True)
    for s in ('top','right','left'):bx.spines[s].set_visible(False)
    bx.spines['bottom'].set_color(RULE)
    bx.set_ylabel('Recall@3m, %',fontsize=11.1,labelpad=8)
    bx.set_xlabel(tr('Высота камеры, м','Camera height, m'),fontsize=11.1,labelpad=8)
    bx.legend(loc='upper left',bbox_to_anchor=(-.02,1.19),frameon=False,ncol=2,
              handlelength=1.2,columnspacing=1.7,fontsize=10.4)
    text(756, 490, tr('Столбцы: один кадр. Recall@3m: ошибка < 3 м.',
                     'Bars: single frame. Recall@3m: position error < 3 m.'), 13.2, MUTED)
    text(756, 512, tr('A: аугментация высоты. T: временное слияние',
                     'A: height augmentation. T: temporal fusion'), 13.2, MUTED)
    text(756, 532, tr('с колёсной одометрией. Это бенчмарк I2O, не VIO.',
                     'with wheel odometry. This is an I2O benchmark, not VIO.'), 13.2, MUTED)

    rule(550)
    text(64, 566, tr('Наклон: центрирование человека в RGB',
                    'Tilt: centering the person in the RGB view'), 17)
    text(64, 595, r'$\theta^*=\frac{1}{2}\!\left[\arctan\!\frac{h}{d}-\arctan\!\frac{H-h}{d}\right]'
         +tr(r'\approx9{,}5^\circ$',r'\approx9.5^\circ$'), 23)
    text(64, 638, tr('h — высота камеры; H — рост; d — дистанция по земле.',
                    'h: camera height; H: person height; d: ground distance.'), 13.3, MUTED)
    text(756, 566, tr('Земля: нижняя граница обзора',
                     'Ground: lower field-of-view boundary'), 17)
    text(756, 598, r'$d_{\rm g}=\frac{h}{\tan(\theta+\beta/2)}$', 24)
    text(1038, 590, tr('1,85 м (Depth)\n2,50 м (RGB)',
                      '1.85 m (Depth)\n2.50 m (RGB)'), 15, TEAL,linespacing=1.15)
    text(756, 642, tr(r'$\beta$ — вертикальный угол обзора; Depth: HD 16:9.',
                     r'$\beta$: full vertical FOV; Depth: HD 16:9.'), 13.3, MUTED)
    rule(665)
    text(64, 680, '[1] Shrestha et al. (2026). Falling Short. Table III.', 12.6,MUTED,url=PAPER)
    text(650, 680, '[2] RealSense D400 Series Datasheet (2025). Table 3-49.', 12.6,MUTED,url=SPEC)

    output = HERE/'en' if en else HERE
    output.mkdir(exist_ok=True)
    name = 'sirius-d435i-mounting'+('-en' if en else '')
    for ext in ('png','pdf','svg'):
        fig.savefig(output/f'{name}.{ext}',dpi=220,facecolor='white')
    plt.close(fig)
    (HERE/'sirius-d435i-mounting-geometry.json').write_text(
        json.dumps(g,indent=2)+'\n',encoding='utf-8')
    print(output/f'{name}.png')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--language',choices=['ru','en'],default='ru')
    render(parser.parse_args().language)
