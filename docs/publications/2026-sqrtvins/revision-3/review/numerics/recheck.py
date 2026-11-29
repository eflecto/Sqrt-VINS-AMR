"""Recompute four stored first updates, including a 60-decimal reference.

Run with Python, NumPy, SciPy and mpmath. The script reads primary matrices
and prints results. The archived ATE comparison uses its existing summary.
"""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

import mpmath as mp
import numpy as np
from scipy import linalg as la


PUBLICATION = Path(__file__).resolve().parents[3]
PROJECT = PUBLICATION.parents[2]
SEQUENCES = ("V1_01_easy", "V1_02_medium", "V1_03_difficult")


def relative(candidate, reference):
    return float(la.norm(candidate - reference) / la.norm(reference))


def bit_matches(candidate, recorded):
    return int(np.sum(candidate.astype("f4").view("u4") == recorded.astype("f4").view("u4")))


def recheck(h, u, r, s_saved, x_base, x_qr):
    # All inputs have already made a round trip through IEEE binary32.
    assert np.array_equal(s_saved, s_saved.T)
    assert not np.count_nonzero(np.tril(u, -1))
    n = len(r)
    a = h @ u.T
    identity = np.eye(n)
    b = np.vstack((a, identity))
    rhs = np.concatenate((r, np.zeros(n)))
    s = identity + a @ a.T
    assert la.svdvals(b)[-1] > 0.99
    q, upper = la.qr(b, mode="economic")
    x_house = u.T @ la.solve_triangular(upper, q.T @ rhs)
    y_svd, _, rank, _ = la.lstsq(b, rhs, lapack_driver="gelss")
    assert rank == n
    x_svd = u.T @ y_svd
    x_chol = u.T @ (a.T @ la.cho_solve(la.cho_factor(s, lower=True), r))
    # Build the dual system afresh in arbitrary precision from the binary inputs.
    # This reference also covers rounding when forming a in binary64.
    with mp.workdps(60):
        hu, uu, rr = (mp.matrix(v.tolist()) for v in (h, u, r))
        ma = hu * uu.T
        weight = mp.cholesky_solve(mp.eye(n) + ma * ma.T, rr)
        x_mp = np.array([float(v) for v in uu.T * ma.T * weight])
    return {
        "s_saved_lambda_1_to_5": la.eigvalsh(s_saved)[:5].tolist(),
        "s_recomputed_lambda_min": float(la.eigvalsh(s)[0]),
        "s_one_cast_from_double_lambda_min": float(la.eigvalsh(s.astype("f4").astype("f8"))[0]),
        "s_formation_frobenius_relative": float(la.norm(s_saved - s) / la.norm(s)),
        "s_formation_absolute_spectral": float(la.norm(s_saved - s, 2)),
        "s_condition": float(np.linalg.cond(s)),
        "augmented_condition": float(np.linalg.cond(b)),
        "recorded_f32_base_relative_mp": relative(x_base, x_mp),
        "recorded_f32_qr_relative_mp": relative(x_qr, x_mp),
        "improvement_factor": relative(x_base, x_mp) / relative(x_qr, x_mp),
        "fp64_house_relative_mp": relative(x_house, x_mp),
        "fp64_svd_relative_house": relative(x_svd, x_house),
        "fp64_cholesky_relative_house": relative(x_chol, x_house),
        "fp64_svd_relative_mp": relative(x_svd, x_mp),
        "fp64_cholesky_relative_mp": relative(x_chol, x_mp),
        "correctly_rounded_components_vs_recorded_qr": bit_matches(x_mp, x_qr),
        "cholesky_rounded_components_vs_recorded_qr": bit_matches(x_chol, x_qr),
    }


def g105():
    folders = [PUBLICATION / "evidence" / name for name in ("arm-original", "arm-qr")]
    assert {p.name for p in folders[0].iterdir()} == {p.name for p in folders[1].iterdir()}
    equal = sorted(p.name for p in folders[0].iterdir() if p.read_bytes() == (folders[1] / p.name).read_bytes())
    assert len(equal) == 10 and "0-dx.txt" not in equal

    def load(folder, field):
        return np.loadtxt(folder / f"0-{field}.txt", skiprows=1, dtype="f4").astype("f8")

    h, u, r, s, dx = (load(folders[0], k) for k in ("H", "U", "r", "S", "dx"))
    out = recheck(np.tril(h), u, r, s, dx, load(folders[1], "dx"))
    out["identical_exports"] = equal
    return out


def euroc(archive, seq, archived_ate):
    def raw(mode, field):
        return archive.read(f"runs/{seq}-{mode}/{field}.txt")

    def load(mode, field):
        return np.loadtxt(BytesIO(raw(mode, field)), dtype="f4").astype("f8")

    assert all(raw("qr", field) == raw("baseline", field) for field in ("H", "U", "r"))
    h, u, r, s, dx = (load("baseline", k) for k in ("H", "U", "r", "S", "dx"))
    assert not np.count_nonzero(np.triu(h, 1))
    out = recheck(h, u, r, s, dx, load("qr", "dx"))
    out["archived_ate_delta_mm"] = 1000 * (archived_ate["qr"]["ate_m"] - archived_ate["baseline"]["ate_m"])
    out["first_pose_s"] = []
    for mode in ("baseline", "qr"):
        first, last, processed, cnt, total = map(int, raw(mode, "coverage").split())
        rows = archive.read(f"runs/{seq}-{mode}/poses.csv").splitlines()[1:]
        first_pose = int(rows[0].split(b",", 1)[0])
        assert int(rows[-1].split(b",", 1)[0]) == last and len(rows) == cnt and processed == total
        out["first_pose_s"].append((first_pose - first) / 1e9)
    return out


if __name__ == "__main__":
    result = {"G105": g105()}
    with ZipFile(PROJECT / "tests/results/2026-11-23-euroc/evidence.zip") as z:
        summaries = json.loads(z.read("results.json"))
        for sequence in SEQUENCES:
            result[sequence] = euroc(z, sequence, summaries[sequence])
    manuscripts = sorted((PUBLICATION / "revision-3").glob("*-manuscript.md"))
    result["reviewed_sha256"] = {p.name: sha256(p.read_bytes()).hexdigest() for p in manuscripts}
    print(json.dumps(result, indent=2))
