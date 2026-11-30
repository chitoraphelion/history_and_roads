import time
from engine import lp_concentration, simulate, window
import scenario1914 as SC

net = SC.network()
allL = SC.lots_plan19()
# пилот: только XVI корпус (один исток Казань → один сток Люблин), затем весь корпус
pilot = [l for l in allL if l.name == "XVI к., 41 пд"]
for title, lots in (("XVI, 41 пд, один исток", pilot), ("XVI корпус целиком", [l for l in allL if l.unit == "XVI"])):
    t = time.time()
    lp = lp_concentration(net, lots, T=60)
    sim = simulate(net, lots, T=60)
    print(f"== {title} ({time.time()-t:.1f}s, vars={lp['nvars']})")
    for l in lots:
        r = net.routes(l.origin, l.dest, 1)[0]
        print(f"  {l.name:22s} план {l.plan}  LP {window(lp['arrivals'][l.name])}  FIFO {window(sim['arrivals'][l.name])}  "
              f"путь {' – '.join(SC.name(n) for n in r)} ({net.route_km(r):.0f} км)")
