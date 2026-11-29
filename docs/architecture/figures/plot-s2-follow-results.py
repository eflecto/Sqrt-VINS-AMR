"""Render the fourth slide from camera 1 in MSMPT sequences-test/s2/out_0.db3."""
import argparse
import sqlite3
import struct
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle
import numpy as np

# Pi log: tests/results/2026-11-20-autolock-pi.md (zero-based frame index).
LOCK_STAMP = 1720161109359190674
BOX = (97, 103, 74, 244)
TEAL, RUST, INK, MUTED, RULE = "#006f73", "#9d4027", "#19242a", "#46535a", "#bac6c8"
HERE = Path(__file__).resolve().parent


def read_frame(database):
    query = """select data from messages join topics on topics.id=messages.topic_id
               where topics.name='/camera_1/color/image_raw'
               order by messages.timestamp limit 1 offset 15"""
    with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True) as conn:
        msg, = conn.execute(query).fetchone()
    # Little-endian ROS 2 CDR Image. Offsets include the four-byte encapsulation.
    sec, nsec, name_length = struct.unpack_from("<iII", msg, 4)
    if sec * 10**9 + nsec != LOCK_STAMP:
        raise ValueError("The recorded frame and the Pi acquisition result do not match")
    offset = (16 + name_length + 3) // 4 * 4
    h, w, encoding_length = struct.unpack_from("<III", msg, offset)
    encoding = msg[offset + 12:offset + 12 + encoding_length - 1]
    offset = (offset + 12 + encoding_length + 1 + 3) // 4 * 4
    step, length = struct.unpack_from("<II", msg, offset)
    if (h, w, encoding, step, length) != (480, 848, b"rgb8", 2544, 1221120):
        raise ValueError("Unexpected image encoding")
    return np.frombuffer(msg, np.uint8, count=length, offset=offset + 8).reshape(h, w, 3)


def render(database):
    frame = read_frame(database)
    for name in ("Montserrat-SemiBold.ttf", "Montserrat-SemiBoldItalic.ttf"):
        font_manager.fontManager.addfont(HERE / "fonts/montserrat" / name)
    plt.rcParams.update({"font.family": "Montserrat", "font.weight": "semibold",
                         "axes.labelweight": "semibold", "text.color": INK,
                         "xtick.color": MUTED, "pdf.fonttype": 42, "svg.fonttype": "path",
                         "mathtext.fontset": "custom", "mathtext.rm": "Montserrat:weight=semibold",
                         "mathtext.it": "Montserrat:style=italic:weight=semibold",
                         "mathtext.fallback": "stixsans"})
    fig = plt.figure(figsize=(12.8, 7.2), facecolor="white")
    def label(x, y, content, px, color=INK, **kwargs):
        return fig.text(x/1280, 1-y/720, content, va="top", color=color, fontsize=px*.72, **kwargs)
    def rule(y):
        fig.add_artist(plt.Line2D([.05, .95], [1-y/720]*2, transform=fig.transFigure, lw=.7, color=RULE))
    def axes(x, y, w, h):
        return fig.add_axes([x/1280, 1-(y+h)/720, w/1280, h/720])

    label(64, 27, "Сопровождение проводника на Raspberry Pi 5", 36)
    label(64, 80, "MSMPT S2  ·  Один человек  ·  35 RGB-D кадров  ·  YOLO26n и KCF на CPU", 20, MUTED)
    rule(116)
    label(64, 137, "Автозахват на кадре 15", 23)
    label(681, 137, "Время обработки кадра", 23)
    photo = axes(64, 180, 558, 558*480/848)
    photo.imshow(frame)
    photo.set_axis_off()
    x, y, w, h = BOX
    for color, lw in (("#131b1d", 3.4), ("#49f4d0", 1.9)):
        photo.add_patch(Rectangle((x-.5, y-.5), w, h, lw=lw, ec=color, fill=False))
    photo.text(x-1, y-13, "ID 1", va="bottom", color="white", size=9.5,
               bbox=dict(fc="#005b58", ec="none", pad=2.3))
    label(64, 507, "Устойчивое наблюдение 1,001 с  ·  Глубина 3,09 м", 16, MUTED)

    label(681, 184, "Медиана по кадрам сопровождения", 17, MUTED)
    ax = axes(831, 230, 359, 110)
    ax.set_xlim(0, 370)
    ax.set_ylim(-.52, 1.5)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#d7dfe0", lw=.7)
    for spine in ("top", "left", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["bottom"].set_color(RULE)
    ax.barh([1, 0], [311.7, 23.6], height=.41, color=[RUST, TEAL], zorder=3)
    ax.set_yticks([1, 0], ["YOLO  (n = 4)", "KCF  (n = 16)"], fontsize=12)
    ax.tick_params(axis="y", left=False, pad=10)
    ax.set_xticks([0, 100, 200, 300], ["0", "100", "200", "300"])
    ax.tick_params(axis="x", labelsize=10, length=3, color=RULE)
    for yy, xx, val, cc in [(1, 311.7, "311,7", RUST), (0, 23.6, "23,6", TEAL)]:
        ax.text(xx+6, yy, val, va="center", fontsize=12, color=cc)
    label(1055, 366, "Время, мс", 15, MUTED)
    label(681, 395, "KCF обновил рамку на 16 из 20 кадров", 20)
    label(681, 424, "сопровождения. На остальных четырёх", 20)
    label(681, 453, "её обновил YOLO.", 20)
    label(681, 505, "2,27 с записи обработаны за 5,49 с.", 19, TEAL)
    rule(555)
    label(64, 578, "Следующий эксперимент — точность пути проводника", 23)
    label(64, 624, r"$\mathrm{RMSE}_{xy}=\sqrt{\frac{1}{N}\sum_{i=1}^{N}"
          r"\|\hat{p}_i-p_i^{\rm ref}\|_2^2}$", 25)
    label(446, 622, "Сравним N пар положений в плоскости XY в одни и те же моменты", 16.5)
    label(446, 647, "в общей системе координат. Эталон — трек человека из MSMPT.", 16.5)
    source = label(64, 696, "Кадр: Larcher et al., MSMPT, S2 (CC BY 4.0). Рамка и время обработки — из прогона Сириус Робот на Pi 5.", 12.5, MUTED)
    source.set_url("https://doi.org/10.5281/zenodo.16418518")
    output = HERE / "sirius-s2-follow-results"
    with plt.rc_context({"font.weight": "normal"}):
        for ext in (".svg", ".pdf", ".png"):
            fig.savefig(output.with_suffix(ext), dpi=220, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    render(parser.parse_args().database)

