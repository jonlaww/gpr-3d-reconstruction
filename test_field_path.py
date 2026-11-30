"""End-to-end test of the .DZT code path with readgssi replaced by a stand-in that serves
ds024-like synthetic lines (9 lines, 1 m spacing, zig-zag, unequal lengths, antfreq as list)."""
import sys, shutil, numpy as np
from pathlib import Path
import gpr_3d_pipeline as g

g.SYNTH_TRUTH["Pipe"].update(x0=1.0, slope=0.5, fill_eps=4.0)
g.SYNTH_TRUTH["Void"].update(xc=4.6, yc=5.0)
vol, x, y, t, f = g.generate_synthetic_series(dy=1.0, y_len=8.0, nx=301, x_len=6.0, eps_r=9.0)
d = Path("test_dzt"); shutil.rmtree(d, ignore_errors=True); d.mkdir()
for k in range(len(y)):
    (d / f"FILE__{120 + k}.DZT").write_bytes(b"stub")

def fake_readgssi(infile, verbose=False, **kw):
    k = int(Path(infile).stem.split("__")[1]) - 120
    tr = vol[k]
    ntr = 301 - (k % 3) * 4                       # unequal line lengths
    tr = tr[:ntr] if k % 2 == 0 else tr[::-1][:ntr]   # odd lines recorded backwards; walker stops early at the far end
    hdr = {"rhf_spm": 50.0, "rhf_range": 55.0, "antfreq": [350, None, None, None]}
    return hdr, {0: tr.T.astype(np.float32)}, None

g.rg.readgssi = fake_readgssi
g.HAS_READGSSI = True
sys.argv = ["x", "--dzt_dir", str(d), "--spacing_m", "1.0", "--fill_eps", "4.0", "--out_dir", "field_assets"]
g.main()
