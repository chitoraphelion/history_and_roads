"""Догоняющий прогон: кандидаты C8, C9 в обоих режимах; дописывает результаты в JSON."""
import json, os, sys
import experiments as X
import scenario1914 as SC
from engine import candidate_routes, lp_concentration

R_JSON = os.path.join(X.ROOT, "docs", "mobilization_results.json")
R_JS = os.path.join(X.ROOT, "site", "data", "mob_1914.js")
res = json.load(open(R_JSON))
full = json.loads(open(R_JS).read()[len("window.MOB="):-2])
net = SC.network(speed=X.SPEED)
sel45 = lambda l: (not l.background) and l.group.startswith(("4-я", "5-я"))
self45 = lambda l: (not l.background) and l.unit in ("Гренадерский", "XVI", "XX", "V", "XVII", "XXV")
selk = lambda l: "КВО" in l.group
selm = lambda l: not l.background


def metrics(arr, L):
    return dict(conc45=X.group_q(arr, L, sel45), field45=X.group_q(arr, L, self45), meanf45=X.mean_arrival(arr, L, self45),
                mean45=X.mean_arrival(arr, L, sel45), mean_kvo=X.mean_arrival(arr, L, selk), mean_main=X.mean_arrival(arr, L, selm),
                sib=round(float(sum(arr[l.name].sum() for l in L if l.unit == "Сибирь"))))


def stress(L):
    for l in L:
        if l.background or X.category(l) in ("второочередные дивизии", "кавалерия и казаки"):
            continue
        l.ready = (3, 5) if X.category(l) == "парки и тылы" else (2, 4)
    return L


for mode, key_res, lots in (("plan", "candidates", SC.lots_plan19()), ("stress", "stress", stress(SC.lots_plan19()))):
    routes = candidate_routes(net, lots)
    for key in ("C8", "C9"):
        c = SC.CANDIDATES[key]
        lp = lp_concentration(SC.network(speed=X.SPEED, candidate=key), lots, T=X.T, extra_routes=routes)
        r = dict(key=key, title=c["title"], src=c["src"], km_new=0)
        r.update(metrics(lp["arrivals"], lots))
        for store in (res, full):
            store[key_res]["rows"] = [x for x in store[key_res]["rows"] if x["key"] != key] + [r]
        b = res[key_res]["base"]
        print(mode, key, "Δ4+5", round(b["mean45"] - r["mean45"], 2), "Δполевые", round(b["meanf45"] - r["meanf45"], 2),
              "ΔКВО", round(b["mean_kvo"] - r["mean_kvo"], 2), "сиб", r["sib"], file=sys.stderr, flush=True)
json.dump(res, open(R_JSON, "w"), ensure_ascii=False, indent=1, default=float)
open(R_JS, "w").write("window.MOB=" + json.dumps(full, ensure_ascii=False, separators=(",", ":"), default=float) + ";\n")
print("ok", file=sys.stderr)
