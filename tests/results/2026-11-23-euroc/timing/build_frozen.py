"""Link the microbenchmark to the same Eigen QR and triangular multipliers as the replay."""
from pathlib import Path
root=Path(__file__).resolve().parent
scope={'__file__':str(root/'build_frozen.py')}
exec((root.parent/'bracketed/build.py').read_text().split("config=here/'config'",1)[0],scope)
obj=scope['compile_']('frozen.cpp','ov_srvins_lib')
scope['link']('run_subscribe_msckf','frozen',{'run_subscribe_msckf.cpp.o':obj,'libov_srvins_lib.so':str(root/'libov_srvins_lib.so')})

