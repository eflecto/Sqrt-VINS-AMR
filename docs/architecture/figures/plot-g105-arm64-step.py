"""Render slide 3 from the G105 audit. Usage: python plot-g105-arm64-step.py AUDIT_ROOT."""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
import numpy as np


def arm_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return [row for row in csv.DictReader(stream)
                if row["architecture"] == "arm64" and row["iteration"] == "0"]


def load_step(root):
    audit, = arm_rows(root / "math/solution-audit.csv")
    rows = sorted(arm_rows(root / "math/increment-components.csv"),
                  key=lambda row: int(row["error_state_index"]))
    n = int(audit["n"])
    if [int(row["error_state_index"]) for row in rows] != list(range(n)):
        raise ValueError("Incomplete G105 correction")
    check = (root / "math/stable-first-step-check.txt").read_text().splitlines()
    if "stable_first_step_check=PASS" not in check:
        raise ValueError("Missing matched-input verification")

    original_dir = root / "arm/trace-full/matrices"
    qr_dir = root / "arm/stable-full/matrices"
    for name in ("H", "r", "U"):
        if (original_dir / f"0-{name}.txt").read_bytes() != (qr_dir / f"0-{name}.txt").read_bytes():
            raise ValueError(f"ARM inputs differ: {name}")
    prior = np.loadtxt(original_dir / "0-U.txt", skiprows=1)
    jacobian = np.tril(np.loadtxt(original_dir / "0-H.txt", skiprows=1))
    residual = np.loadtxt(original_dir / "0-r.txt", skiprows=1)
    whitened = jacobian @ prior.T
    identity = np.eye(n)
    stored = np.loadtxt(original_dir / "0-S.txt", skiprows=1)
    recomputed = identity + whitened @ whitened.T
    np.testing.assert_array_equal(stored, stored.T)
    spectra = np.array([np.linalg.eigvalsh(matrix) for matrix in (stored, recomputed)])
    formation_error = np.linalg.norm(stored - recomputed, "fro") / np.linalg.norm(recomputed, "fro")
    np.testing.assert_allclose(formation_error, float(audit["S_formation_relative_error"]), rtol=1e-6)
    np.testing.assert_allclose(spectra[:, 0], [float(audit["stored_S_min"]),
                                               float(audit["recomputed_S_min"])], atol=4e-8)
    augmented = np.vstack((whitened, identity))
    condition = np.linalg.cond(augmented)
    np.testing.assert_allclose(condition, float(audit["augmented_A_condition"]), rtol=1e-8)
    original = np.loadtxt(original_dir / "0-dx.txt", skiprows=1)
    candidate = np.loadtxt(qr_dir / "0-dx.txt", skiprows=1)
    reference = np.array([float(row["qr_reference"]) for row in rows])
    # Reconstruct an independent solution using the thin QR of the augmented problem.
    q, r_factor = np.linalg.qr(augmented, mode="reduced")
    rhs = np.concatenate((residual, np.zeros(n)))
    recomputed_update = prior.T @ np.linalg.solve(r_factor, q.T @ rhs)
    np.testing.assert_allclose(recomputed_update, reference, rtol=1e-7, atol=1e-12)
    errors = [np.linalg.norm(dx - reference) / np.linalg.norm(reference)
              for dx in (original, candidate)]
    expected_qr = dict(line.split("=", 1) for line in check)["stable_recorded_relative_qr"]
    np.testing.assert_allclose(errors, [float(audit["recorded_dx_relative_qr"]),
                                       float(expected_qr)], rtol=1e-10, atol=0)
    angles = np.rad2deg(np.array([original[:3], candidate[:3], reference[:3]]))
    return spectra, formation_error, condition, angles, errors, n


def decimal(value, places):
    return f"{value:.{places}f}".replace("-", "−").replace(".", ",")


def scientific(value, places=2):
    exponent = int(np.floor(np.log10(value)))
    mantissa = f"{value / 10**exponent:.{places}f}".replace(".", "{,}")
    return rf"{mantissa}\times 10^{{{exponent}}}"


def render(root):
    spectra, formation_error, condition, angles, (error_original, error_qr), n = load_step(root)
    ink, muted, grid = "#19242a", "#46535a", "#ccd2d4"
    original_c, qr_c = "#9d4027", "#006f73"
    for font in ("Montserrat-SemiBold.ttf", "Montserrat-SemiBoldItalic.ttf"):
        font_manager.fontManager.addfont(Path(__file__).parent / "fonts" / "montserrat" / font)
    upright = "Montserrat:weight=semibold"
    italic = "Montserrat:style=italic:weight=semibold"
    plt.rcParams.update({"font.family": "Montserrat", "font.weight": "semibold", "font.size": 15,
                         "axes.labelweight": "semibold", "mathtext.fontset": "custom",
                         "mathtext.rm": upright, "mathtext.sf": upright, "mathtext.bf": upright,
                         "mathtext.it": italic, "mathtext.bfit": italic, "mathtext.cal": italic,
                         "mathtext.tt": upright, "mathtext.fallback": "stixsans",
                         "text.color": ink, "axes.labelcolor": ink, "xtick.color": ink,
                         "ytick.color": ink, "axes.edgecolor": ink, "axes.linewidth": .8,
                         "pdf.fonttype": 42, "svg.fonttype": "path"})
    fig = plt.figure(figsize=(16, 9), facecolor="white")
    left_x, right_x = .055, .528

    def rule(y):
        fig.add_artist(plt.Line2D([.055, .956], [y, y], transform=fig.transFigure,
                                  color="#9da8ab", linewidth=.8))

    fig.text(left_x, .938, "Численная устойчивость первого шага инициализации",
             size=27, weight="semibold")
    fig.text(left_x, .889, f"G105   ·   ARM64   ·   {n} компонент состояния   ·   "
             "одинаковые входные матрицы и вектор невязок в обоих запусках", size=15, color=muted)
    rule(.864)
    fig.text(left_x, .817, "Исходный шаг √VINS  ·  Холецкий, FP32", weight="semibold", size=17)
    fig.text(right_x, .817, "Модифицированный шаг √VINS++  ·  QR, FP64", weight="semibold", size=17)
    fig.text(left_x, .755, r"$S=I+AA^\top,\qquad Sz=r,\qquad \delta x=U^\top A^\top z$", size=19)
    fig.text(left_x, .698, r"$v^\top S v=\|v\|_2^2+\|A^\top v\|_2^2"
             r"\quad\Rightarrow\quad\lambda_{\min}(S)\geq 1$", size=17)
    fig.text(right_x, .755, r"$y_*=\arg\min_y\,\left(\|Ay-r\|_2^2+\|y\|_2^2\right),"
             r"\qquad \delta x=U^\top y_*$", size=19)
    fig.text(right_x, .698, r"$B=[\,A^\top\;\; I\,]^\top=QR,\quad b=[\,r^\top\;\; 0\,]^\top,"
             r"\quad Ry_*=Q^\top b$", size=16.5)
    fig.text(left_x, .642, r"$P=U^\top U$ — априорная ковариация.   $A=HU^\top$, где $H$ — "
             r"сжатый якобиан, $r$ — нормированная невязка, $\delta x$ — поправка состояния.",
             size=14.2, color=muted)
    rule(.614)
    fig.text(left_x, .566, "(а)  Нижняя часть спектра матрицы инноваций", size=17, weight="semibold")
    fig.text(right_x, .566, "(б)  Локальная поправка ориентации", size=17, weight="semibold")
    fig.text(left_x, .528, r"$\|S_{32}-S_{64}\|_F/\|S_{64}\|_F=" + scientific(formation_error)
             + "$", size=14, color=muted)
    angle_error = np.linalg.norm(angles[0] - angles[2])
    fig.text(right_x, .528, r"Для исходного шага $\|\delta\theta-\delta\theta_{\rm ref}\|_2="
             + decimal(angle_error, 3).replace(",", "{,}") + r"^\circ$", size=14, color=muted)

    left = fig.add_axes([.112, .276, .351, .204])
    right = fig.add_axes([.595, .276, .350, .204])
    for ax in (left, right):
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(length=4, pad=4, labelsize=13)
        ax.grid(axis="y", color=grid, linewidth=.6)
        ax.set_axisbelow(True)
        ax.axhline(0, color="#656e72", linewidth=.75)
    order = np.arange(1, 9)
    left.plot(order, spectra[0, :8], ls="none", marker="s", ms=6.3, color=original_c,
              label=r"Сохранённая $S$, FP32", zorder=4)
    left.plot(order, spectra[1, :8], ls="none", marker="o", ms=9, mfc="none",
              mew=1.2, color=ink, label=r"Пересчёт $S$, FP64", zorder=5)
    left.axhline(1, ls=(0, (3, 3)), lw=.95, color=ink, zorder=1)
    left.annotate(decimal(spectra[0, 0], 4), (1, spectra[0, 0]), xytext=(11, 0),
                  textcoords="offset points", va="center", size=14, color=original_c)
    left.set(xlim=(.62, 8.38), ylim=(-.35, 1.16), xticks=order)
    left.set_yticks([0, .5, 1], labels=["0", "0,5", "1"])
    left.set_ylabel(r"Собственное значение $\lambda_i$", fontsize=13)
    left.set_xlabel(r"Индекс $i$ по возрастанию $\lambda_i$", fontsize=14)
    left.legend(loc="lower left", bbox_to_anchor=(-.02, 1.015), ncol=2, fontsize=12.5,
                frameon=False, handlelength=1, columnspacing=1.15, borderaxespad=0)

    positions = np.arange(3)
    width = .27
    right.bar(positions - width / 2, angles[0], width, color=original_c, label="Исходный шаг")
    right.bar(positions + width / 2, angles[1], width, color=qr_c, label="QR")
    right.plot(positions + width / 2, angles[2], ls="none", marker="_", color=ink, ms=23,
               mew=1.8, label="Эталон FP64", zorder=4)
    right.annotate(decimal(angles[0, 1], 3) + "°", (1 - width/2, angles[0, 1]),
                   xytext=(-3, -5), textcoords="offset points", ha="right",
                   va="top", color=original_c, size=13)
    right.annotate(decimal(angles[1, 1], 3) + "°", (1 + width/2, angles[1, 1]),
                   xytext=(22, 0), textcoords="offset points", va="center", color=qr_c, size=13)
    right.set(xlim=(-.5, 2.5), ylim=(-.82, .32), xticks=positions,
              xticklabels=[r"$\delta\theta_x$", r"$\delta\theta_y$", r"$\delta\theta_z$"])
    right.set_yticks([-.75, -.50, -.25, 0, .25])
    right.yaxis.set_major_formatter(ticker.FuncFormatter(
        lambda value, _: decimal(value, 2) if value else "0"))
    right.set_ylabel("Угловая поправка, °", fontsize=14)
    right.set_xlabel("Компонента вектора малого поворота", fontsize=14)
    handles, labels = right.get_legend_handles_labels()
    leg_order = [labels.index(k) for k in ("Исходный шаг", "QR", "Эталон FP64")]
    right.legend([handles[i] for i in leg_order], [labels[i] for i in leg_order],
                 loc="lower left", bbox_to_anchor=(-.02, 1.015), ncol=3, fontsize=12.5,
                 frameon=False, handlelength=1.1, columnspacing=1.1, borderaxespad=0)

    rule(.173)
    fig.text(left_x, .123, r"Относительная ошибка полной поправки", weight="semibold", size=16)
    fig.text(left_x, .066, r"$\varepsilon_\delta=\|\delta x-\delta x_{\rm ref}\|_2"
             r"/\|\delta x_{\rm ref}\|_2$", size=18)
    fig.text(.405, .117, "Исходный шаг", color=original_c, size=15)
    fig.text(.405, .066, decimal(error_original, 6), color=original_c, size=19, weight="semibold")
    fig.text(.554, .117, "Шаг QR", color=qr_c, size=15)
    fig.text(.554, .066, "$" + scientific(error_qr, 3) + "$", color=qr_c, size=20)
    fig.text(.713, .117, "Обусловленность в FP64", size=15)
    fig.text(.713, .066, r"$\kappa_2(S)\simeq " + scientific(spectra[1, -1]/spectra[1, 0])
             + r",\quad\kappa_2(B)\simeq " + scientific(condition) + "$", size=16)
    fig.text(left_x, .018, r"$\delta x_{\rm ref}$ — независимое QR-решение в FP64 на тех же входах. "
             "Поправка QR с ARM64 записана после округления в FP32.", color=muted, size=13)
    out = Path(__file__).resolve().parent / "sirius-g105-arm64-step"
    # Text already has weight 600. Resolve STIX fallback symbols at their native weight.
    with plt.rc_context({"font.weight": "normal"}):
        for ext in (".png", ".pdf", ".svg"):
            fig.savefig(out.with_suffix(ext), dpi=240, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audit_root", type=Path)
    render(parser.parse_args().audit_root)
