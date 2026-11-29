"""Find today's latest Pi field capture, including mounted external disks."""
from datetime import date
from pathlib import Path
import re
import sys

root = Path.home() / "sqrtvins_ws/recordings"
pointer = root / ".d435i-current"
referenced = Path(pointer.read_text().strip()) if pointer.is_file() else None
day = date.today().isoformat()
paths = set((root / day).glob("pi-d435i-*"))
if referenced and referenced.is_dir():
    paths.add(referenced)
mounts = set()
for line in Path("/proc/self/mountinfo").read_text().splitlines():
    before, after = line.split(" - ", 1)
    source = after.split()[1]
    target = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), before.split()[4]))
    if source.startswith("/dev/") and target not in {Path("/"), Path("/boot"), Path("/boot/firmware")}:
        mounts.add(target)
for mount in mounts:
    # A bounded directory walk covers a mounted $HOME, recordings, or the usual USB directory.
    pending=[(mount,0)]
    while pending:
        folder,depth=pending.pop()
        if depth>7 or folder.name.startswith("."):
            continue
        try:
            for child in folder.iterdir():
                if child.is_symlink() or not child.is_dir():
                    continue
                if re.fullmatch(r"pi-d435i-\d{6}-\d+",child.name):
                    dates=[p for p in child.parts if re.fullmatch(r"20\d\d-\d\d-\d\d",p)]
                    if (dates and dates[-1]==day) or (not dates and date.fromtimestamp(child.stat().st_mtime).isoformat()==day):
                        paths.add(child)
                    continue
                if child.name in {"proc","sys","dev","usr","lib","bin","etc","install","build","log","lost+found"}:
                    continue
                pending.append((child,depth+1))
        except OSError:
            continue
paths={path.resolve() for path in paths if re.fullmatch(r"pi-d435i-\d{6}-\d+",path.name)}
print("Current pointer:",referenced,"mounted filesystems:",sorted(map(str,mounts)),file=sys.stderr)
for path in sorted(paths,key=lambda p:p.name):
    print(path,"closed" if (path/"stereo-imu/metadata.yaml").exists() else "open/incomplete",file=sys.stderr)
if not paths:
    sys.exit("No captures found")
latest=max(paths,key=lambda p:(p.name,str(p)==str(referenced)))
print(latest)
