"""Independent offline audit of the recorded initialization step and plotted spectrum."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import numpy as np

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("evidence", type=Path)
parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent)
args = parser.parse_args()
evidence = args.evidence.resolve()
output = args.output.resolve()
assert output != evidence and not output.is_relative_to(evidence)
output.mkdir(parents=True, exist_ok=True)
hashes = json.loads((evidence/"manifest.sha256.json").read_text())
for filename, checksum in hashes.items():
    assert hashlib.sha256((evidence/filename).read_bytes()).hexdigest() == checksum
first = evidence/"arm-original"
modified = evidence/"arm-qr"
same_inputs = sorted(f.name for f in first.iterdir() if f.name != "0-dx.txt")
assert len(same_inputs) == 10
assert all((modified/f).read_bytes() == (first/f).read_bytes() for f in same_inputs)

def read(key, folder=first):
    return np.loadtxt(folder/f"0-{key}.txt", skiprows=1)

upper = read("U")
jacobian = np.tril(read("H"))
A = jacobian @ upper.T
identity = np.eye(45)
saved = read("S")
reference = identity + A @ A.T
assert np.array_equal(saved,saved.T)
sorted_saved, sorted_reference = np.linalg.eigvalsh(saved), np.linalg.eigvalsh(reference)
system = np.vstack((A, identity))
right = np.r_[read("r"), np.zeros(45)]
q, r = np.linalg.qr(system)
delta = upper.T @ np.linalg.solve(r, q.T @ right)
svd_delta = upper.T @ np.linalg.lstsq(system, right, rcond=None)[0]
L = np.linalg.cholesky(reference)
llt_delta = upper.T @ A.T @ np.linalg.solve(L.T,np.linalg.solve(L,read("r")))
def deviation(other):
    return float(np.linalg.norm(other-delta) / np.linalg.norm(delta))
report = dict(verified_files=len(hashes),same_inputs=same_inputs,
              spectrum_reconstructed_fp64_min=float(sorted_reference[0]),
              spectrum_recorded_fp32_min=float(sorted_saved[0]),
              negative_eigenvalues=int(np.count_nonzero(sorted_saved<0)),
              first_five_FP32=sorted_saved[:5].tolist(),
              first_five_FP64=sorted_reference[:5].tolist(),
              float32_recorded_relative_error=deviation(read("dx")),
              mixed_precision_recorded_relative_error=deviation(read("dx", modified)),
              svd64_vs_qr64=deviation(svd_delta),llt64_vs_qr64=deviation(llt_delta),
              frobenius_relative_formation_error=float(np.linalg.norm(saved-reference)/np.linalg.norm(reference)),
              source="Retained 45x45 first-step matrices; comparison on identical ARM64 inputs, offline NumPy reconstruction")
historical = next(x for x in csv.DictReader((evidence/"solution-audit.csv").open()) if x["architecture"]=="arm64")
assert abs(report["spectrum_recorded_fp32_min"] - float(historical["stored_S_min"])) < 4e-8
assert abs(report["spectrum_reconstructed_fp64_min"]-1) < 2e-8
assert abs(report["float32_recorded_relative_error"]-float(historical["recorded_dx_relative_qr"])) < 1e-7
assert report["negative_eigenvalues"]==1 and report["mixed_precision_recorded_relative_error"] < 2e-8
with (output/"spectrum.csv").open("w",encoding="utf-8",newline="") as file:
    w=csv.writer(file); w.writerow(["index","saved_FP32","reconstructed_FP64"])
    w.writerows(zip(range(1,46),sorted_saved,sorted_reference))
with (output/"plot-data.csv").open("w",encoding="utf-8",newline="") as file:
    w=csv.writer(file); w.writerow(["index","saved_FP32","reconstructed_FP64"])
    w.writerows(zip(range(1,6),sorted_saved[:5],sorted_reference[:5]))
(output/"verification.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report,indent=2))
