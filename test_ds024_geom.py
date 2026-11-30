"""Synthetic stand-in for GPRbase ds024 geometry: 9 lines, 1 m apart, diagonal pipe (truth eps 9, r 0.16, PVC fill eps 4)."""
import sys, numpy as np, gpr_3d_pipeline as g
slope = float(sys.argv[1]) if len(sys.argv) > 1 else 0.5
x0 = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0; xl = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
g.SYNTH_TRUTH["Pipe"].update(x0=x0, slope=slope)
g.SYNTH_TRUTH["Void"].update(xc=4.6, yc=5.0)
vol, x, y, t, f = g.generate_synthetic_series(dy=1.0, y_len=8.0, nx=int(xl / 0.02), x_len=xl, eps_r=9.0)
vc, ts, _ = g.preprocess_volume(vol, t)
fit = g.fit_velocity_hyperbola(vc, x, y, ts)
foc = g.estimate_eps_by_focusing(vc, x[1]-x[0], ts[1]-ts[0])[0]
print(f"slope {slope} ({fit['crossing_deg']:.0f} deg) | focusing {foc} | naive {fit['eps_naive']} | point {fit['eps_point']} | "
      f"dt_echo {fit['dt_echo_ns']:.2f} ns | PVC-fill {fit['eps_pvc_fill'][0]:.2f} (r={fit['eps_pvc_fill'][1]:.3f}) | "
      f"air-fill {fit['eps_air_fill'][0]:.2f} (r={fit['eps_air_fill'][1]:.3f})")
