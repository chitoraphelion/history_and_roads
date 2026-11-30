import sys, time
import numpy as np
from engine import lp_concentration, simulate, window
import scenario1914 as SC

import json
speed = float(sys.argv[1]) if len(sys.argv) > 1 else 250
opts = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
net = SC.network(speed=speed)
lots = SC.lots_plan19(**opts)
t = time.time()
lp = lp_concentration(net, lots, T=60, k_routes=3)
t1 = time.time() - t
sim = simulate(net, lots, T=70)
print(f"LP {t1:.1f}s vars={lp['nvars']}  FIFO unfinished={sim['unfinished']}  speed={speed}")
errs = []
for l in lots:
    if l.background:
        print(f"  {l.name:24s} фон LP {window(lp['arrivals'][l.name])} всего {lp['arrivals'][l.name].sum():.0f}/{l.echelons}")
        continue
    w_lp, w_s = window(lp["arrivals"][l.name]), window(sim["arrivals"][l.name])
    e = ""
    if l.plan and w_lp[0]:
        d0, d1 = w_lp[0] - l.plan[0], w_lp[1] - l.plan[1]
        errs.append((d0, d1, l.name)); e = f"Δ({d0:+d},{d1:+d})"
    print(f"  {l.name:24s} {l.group:18s} план {str(l.plan):9s} LP {str(w_lp):9s} {e:10s} FIFO {w_s}")
a = np.array([[x, y] for x, y, _ in errs])
print("MAE начало/конец окна:", np.abs(a).mean(0).round(2), " медиана Δ:", np.median(a, 0))
# загруженность участков
top = {}
for (ai, d), v in lp["load"].items():
    k = net.arcs[ai][3]; capd = net.cap(k, d + 1)
    if capd > 0 and v >= 0.98 * capd:
        top.setdefault((net.arcs[ai][0], net.arcs[ai][1]), []).append(d + 1)
print("Насыщенные дуги (дни):")
for (u, v), ds in sorted(top.items(), key=lambda x: -len(x[1]))[:15]:
    print(f"  {SC.name(u)} → {SC.name(v)}: {len(ds)} дн., {min(ds)}–{max(ds)}")
