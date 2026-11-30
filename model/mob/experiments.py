"""Эксперименты: план № 19, факт 1914, «одна новая линия», стресс-тест готовности, правила управления.

Общие правила сравнения (после ревью Codex): один горизонт T для LP и симуляции; в обоих ограничены участки и
выгрузка; окна прибытия — от ПОЛНОГО числа эшелонов партии (недоставка видна как «не достигнуто»);
средний день прибытия — по основным партиям, недоставленный эшелон считается прибывшим в T+5.
Контрфакты: набор маршрутов «после» включает все маршруты «до» (вложенность).

Выход: docs/mobilization_results.json, site/data/mob_1914.js
"""
import json
import os
import sys
import time

import numpy as np

from engine import candidate_routes, lp_concentration, simulate, window
import scenario1914 as SC

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
T = 70
SPEED = 250.0
t0 = time.time()


def log(msg):
    print(f"[{time.time() - t0:5.0f}s] {msg}", file=sys.stderr, flush=True)


def by_day(profile, day):
    return float(np.sum(profile[:day]))


def mean_arrival(arr, lots, sel):
    num = den = 0.0
    for l in lots:
        if sel(l):
            p = arr[l.name]
            got = p.sum()
            num += float((p * np.arange(1, len(p) + 1)).sum()) + (l.echelons - got) * (T + 5)
            den += l.echelons
    return num / den if den else None


def group_q(arr, lots, sel, q=0.95):
    tot = None
    n = 0
    for l in lots:
        if sel(l):
            tot = arr[l.name] if tot is None else tot + arr[l.name]
            n += l.echelons
    if tot is None:
        return None
    return window(tot, (q, q), total=n)[1]


def category(l):
    if l.background:
        return "фон"
    nm = l.name
    if "парки" in nm or "тылы" in nm:
        return "парки и тылы"
    # «Кавк. к.» (III Кавказский корпус) — пехота; кавалерия — «кав.», «кд», казачьи части (ошибка найдена Codex)
    if not nm.startswith("III Кавк.") and ("каз" in nm.lower() or "кав" in nm.lower() or "кд" in nm):
        return "кавалерия и казаки"
    if l.unit.endswith("пд"):
        return "второочередные дивизии"
    return "войска корпусов"


def rows_of(arr, lots, sim=None):
    out = []
    for l in lots:
        if l.background:
            continue
        out.append(dict(name=l.name, unit=l.unit, group=l.group, cat=category(l), origin=SC.name(l.origin),
                        dest=SC.name(l.dest), echelons=l.echelons, ready=list(l.ready), plan=list(l.plan) if l.plan else None,
                        lp=list(window(arr[l.name], total=l.echelons)), delivered=round(float(arr[l.name].sum()), 1),
                        sim=list(window(sim[l.name], total=l.echelons)) if sim else None, src=l.src))
    return out


def errors(rows):
    by = {}
    for r in rows:
        if r["plan"] and r["lp"][0]:
            e1 = (r["lp"][1] - r["plan"][1]) if r["lp"][1] else None
            by.setdefault(r["cat"], []).append((r["lp"][0] - r["plan"][0], e1))
    out = {}
    allv = []
    for c, v in by.items():
        a0 = np.array([x for x, _ in v], float)
        a1 = np.array([y for _, y in v if y is not None], float)
        out[c] = dict(n=len(v), mae=[round(float(np.abs(a0).mean()), 2), round(float(np.abs(a1).mean()), 2) if len(a1) else None],
                      mean=[round(float(a0.mean()), 2), round(float(a1.mean()), 2) if len(a1) else None],
                      undelivered=sum(1 for _, y in v if y is None))
        allv += v
    a0 = np.array([x for x, _ in allv], float)
    a1 = np.array([y for _, y in allv if y is not None], float)
    out["все"] = dict(n=len(allv), mae=[round(float(np.abs(a0).mean()), 2), round(float(np.abs(a1).mean()), 2)],
                      mean=[round(float(a0.mean()), 2), round(float(a1.mean()), 2)], undelivered=sum(1 for _, y in allv if y is None))
    return out


def main_route(net, lp, lots, li, cands):
    """Маршрут, «извлечённый из LP»: кандидат с наибольшим потоком на своём самом слабом участке."""
    use = {}
    for (lj, a, d), v in lp["flow"].items():
        if lj == li:
            use[a] = use.get(a, 0.0) + v
    return max(cands, key=lambda r: min(use.get(a, 0.0) for a in net.path_arcs(r)))


def arc_series(net, lp, lots):
    groups = {}
    for (li, a, d), v in lp["flow"].items():
        l = lots[li]
        g = "фон" if l.background else ("КВО" if "КВО" in l.group else l.group.split(" (")[0])
        k = net.arcs[a][3]
        dirn = 0 if net.arcs[a][0] == net.sections[k].u else 1
        groups.setdefault((k, dirn), {}).setdefault(g, np.zeros(T))[min(d, T - 1)] += v
    return [dict(k=k, dir=dn, g={g: [round(float(x), 2) for x in arr] for g, arr in gs.items()}) for (k, dn), gs in groups.items()]


def saturated(net, lp):
    sat = {}
    for (a, d), v in lp["load"].items():
        k = net.arcs[a][3]
        c = net.cap(k, d + 1)
        if c > 0 and v >= 0.98 * c:
            sat.setdefault(k, set()).add(d + 1)
    return sat


def run():
    res = dict(meta=dict(T=T, speed=SPEED, dt=0.5, m1="18 (31) июля 1914"))
    sel_main = lambda l: not l.background
    sel_kvo = lambda l: "КВО" in l.group
    sel45 = lambda l: (not l.background) and l.group.startswith(("4-я", "5-я"))
    FIELD = ("Гренадерский", "XVI", "XX", "V", "XVII", "XXV")
    self45 = lambda l: (not l.background) and l.unit in FIELD

    # ---------------------------------------------------------------- E1: план № 19
    net = SC.network(speed=SPEED)
    lots = SC.lots_plan19()
    base_routes = candidate_routes(net, lots)
    lp = lp_concentration(net, lots, T=T)
    lp_routes = {l.name: main_route(net, lp, lots, i, base_routes[l.name]) for i, l in enumerate(lots)}
    sim_lpr = simulate(net, lots, T=T, rule="fifo", routes=lp_routes)
    rows = rows_of(lp["arrivals"], lots, sim_lpr["arrivals"])
    sat = saturated(net, lp)
    res["plan"] = dict(rows=rows, errors=errors(rows),
                       bg_delivered={l.name: [round(float(lp["arrivals"][l.name].sum())), l.echelons] for l in lots if l.background},
                       saturated=sorted(([SC.name(net.sections[k].u), SC.name(net.sections[k].v), len(ds), min(ds), max(ds)]
                                         for k, ds in sat.items()), key=lambda x: -x[2]))
    res["network"] = dict(
        nodes={n: dict(name=SC.name(n), lat=SC.coord(n)[0], lon=SC.coord(n)[1]) for n in net.nodes},
        sections=[dict(u=s.u, v=s.v, km=round(s.km), road=SC.ROADS[s.road].name if s.road in SC.ROADS else s.road,
                       pairs=s.pairs if s.pairs is not None else SC.ROADS[s.road].full, src=s.src,
                       sat_days=len(sat.get(k, ()))) for k, s in enumerate(net.sections)],
        series=arc_series(net, lp, lots))
    log(f"E1 план: ошибки {res['plan']['errors']['все']}")
    sens = []
    for sp in (210.0, 290.0):
        lps = lp_concentration(SC.network(speed=sp), lots, T=T)
        sens.append(dict(speed=sp, errors=errors(rows_of(lps["arrivals"], lots))["все"]))
        log(f"E1 скорость {sp}: {sens[-1]['errors']}")
    res["plan"]["speed_sensitivity"] = [dict(speed=SPEED, errors=res["plan"]["errors"]["все"])] + sens

    # ---------------------------------------------------------------- E2: факт 1914
    lots_f = SC.lots_plan19(xx_in_4th_army=False, caucasus3_to="lublin")
    for l in lots_f:   # III Кавказский — в 4-ю армию (cm-caucasus-army4; Айрапетов, с. 190)
        if l.unit == "III Кавказский":
            l.group = "4-я армия"
            l.forbid_roads = ()
    lpf = lp_concentration(net, lots_f, T=T)
    A = lpf["arrivals"]

    def frac(unit, day):
        ls = [l for l in lots_f if l.unit == unit]
        return sum(by_day(A[l.name], day) for l in ls) / sum(l.echelons for l in ls)

    def div_eq(day, names, thr=0.9):
        out = []
        for nm in names:
            l = next(l for l in lots_f if l.name == nm)
            out.append((nm, by_day(A[nm], day), l.echelons, by_day(A[nm], day) >= thr * l.echelons))
        return out

    names_core = ["Гренад. к., 1 гд", "Гренад. к., 2 гд", "XVI к., 41 пд", "XVI к., 45 пд", "XVI к., 47 пд"]
    names_c3 = ["III Кавк. к., 21 пд", "III Кавк. к., 52 пд"]
    day_start = 23   # «к началу М24» = к концу М23
    core = div_eq(day_start, names_core)
    c3 = div_eq(day_start, names_c3)
    n_core = sum(1 for x in core if x[3])
    n_c3 = sum(1 for x in c3 if x[3])
    xvi_all = sum(A[l.name] for l in lots_f if l.unit == "XVI")
    xvi_n = sum(l.echelons for l in lots_f if l.unit == "XVI")
    res["fact"] = dict(
        boundary="к началу М24 (= к концу М23) — начало наступления 10 (23) августа",
        army4=dict(xiv="XIV к. (18 пд и 2 стр. бр.) в районе с начала мобилизации; по Айрапетову — ослаблен изъятиями, в счёте условно 1,5",
                   core=[[a, round(b), c, d] for a, b, c, d in core], c3=[[a, round(b), c, d] for a, b, c, d in c3],
                   eq_without_c3=1.5 + n_core, eq_with_c3=1.5 + n_core + n_c3, source_value=6.5),
        checks=[
            dict(claim="Эшелоны XVI корпуса ещё прибывали в Люблин к началу наступления 10 (23) авг. (Айрапетов, с. 190)",
                 model=f"к началу М24 не прибыло {(1 - frac('XVI', day_start)) * 100:.0f}% эшелонов XVI к.; "
                       f"все — к концу М{window(xvi_all, (1, 1), total=xvi_n)[1]}",
                 ok=bool(frac("XVI", day_start) < 0.995), src="air-army4-m24"),
            dict(claim="III Кавказский корпус к началу наступления ещё не прибыл (Айрапетов, с. 190)",
                 model=f"в модели к началу М24 прибыло {frac('III Кавказский', day_start) * 100:.0f}% его эшелонов",
                 ok=bool(frac("III Кавказский", day_start) < 0.5), src="air-army4-m24"),
            dict(claim="III Кавказский к 30 авг. н. ст. (М31) участвует в бою на фланге 4-й армии (Айрапетов, с. 212) — дата боя, не окончания перевозки",
                 model=f"прибыло {frac('III Кавказский', 31) * 100:.0f}% к концу М31", ok=bool(frac("III Кавказский", 31) > 0.5),
                 src="cm-caucasus-present-0830"),
            dict(claim="XXIV корпус к 15 (28) авг. (М29) уже действует в 8-й армии у Галича (Герасимов, т. 1, с. 487)",
                 model=f"прибыло {frac('XXIV', 29) * 100:.0f}% к концу М29 (в модели — к Проскурову; Галич в сеть не входит)",
                 ok=bool(frac("XXIV", 29) > 0.5), src="cm-xxiv-present-0828"),
        ],
        rows=rows_of(A, lots_f))
    log(f"E2 факт: 4-я армия к началу М24: {1.5 + n_core} без III Кавк., {1.5 + n_core + n_c3} с ним")

    # ---------------------------------------------------------------- E3: одна новая линия (при плановой готовности)
    def metrics(arr, L):
        return dict(conc45=group_q(arr, L, sel45), field45=group_q(arr, L, self45),
                    meanf45=mean_arrival(arr, L, self45), mean45=mean_arrival(arr, L, sel45),
                    mean_kvo=mean_arrival(arr, L, sel_kvo), mean_main=mean_arrival(arr, L, sel_main),
                    sib=round(float(sum(arr[l.name].sum() for l in L if l.unit == "Сибирь"))))
    base = metrics(lp["arrivals"], lots)
    cand = []
    for key, c in SC.CANDIDATES.items():
        lpc = lp_concentration(SC.network(speed=SPEED, candidate=key), lots, T=T, extra_routes=base_routes)
        r = dict(key=key, title=c["title"], src=c["src"], km_new=round(sum(SC.km(u, v) for (u, v, p) in c.get("new", []))))
        r.update(metrics(lpc["arrivals"], lots))
        cand.append(r)
        log(f"E3 {key}: Δ ср. 4+5 = {base['mean45'] - r['mean45']:.2f}, Δ КВО = {base['mean_kvo'] - r['mean_kvo']:.2f}")
    res["candidates"] = dict(base=base, rows=cand)

    # ---------------------------------------------------------------- E3b: стресс-тест «вся полевая готовность к М2—5»
    def stress(L):
        for l in L:
            if l.background or category(l) in ("второочередные дивизии", "кавалерия и казаки"):
                continue
            l.ready = (3, 5) if category(l) == "парки и тылы" else (2, 4)
        return L
    lots_s = stress(SC.lots_plan19())
    routes_s = candidate_routes(net, lots_s)
    lps = lp_concentration(net, lots_s, T=T)
    sbase = metrics(lps["arrivals"], lots_s)
    srows = []
    for key, c in SC.CANDIDATES.items():
        lpc = lp_concentration(SC.network(speed=SPEED, candidate=key), lots_s, T=T, extra_routes=routes_s)
        r = dict(key=key, title=c["title"])
        r.update(metrics(lpc["arrivals"], lots_s))
        srows.append(r)
        log(f"E3b {key}: Δ ср. полевых 4+5 = {sbase['meanf45'] - r['meanf45']:.2f}, Δ КВО = {sbase['mean_kvo'] - r['mean_kvo']:.2f}")
    sat_s = saturated(net, lps)
    res["stress"] = dict(base=sbase, rows=srows, units=rows_of(lps["arrivals"], lots_s),
                         saturated=sorted(([SC.name(net.sections[k].u), SC.name(net.sections[k].v), len(ds), min(ds), max(ds)]
                                           for k, ds in sat_s.items()), key=lambda x: -x[2])[:12])

    # ---------------------------------------------------------------- E4: правила управления (один горизонт, выгрузка учтена)
    hf = [dict(key="lp", title="Оптимум на объединении кандидатных маршрутов (LP, дробный)", **metrics(lp["arrivals"], lots))]
    hf.append(dict(key="lp_routes_fifo", title="Маршруты, извлечённые из LP; на станциях очередь «кто раньше пришёл»",
                   **metrics(sim_lpr["arrivals"], lots)))
    for l in lots:
        l.priority = l.plan[0] if l.plan else 99
    sim_pr = simulate(net, lots, T=T, rule="priority", routes=lp_routes)
    hf.append(dict(key="lp_routes_priority", title="Те же маршруты; приоритет по плановому сроку прибытия", **metrics(sim_pr["arrivals"], lots)))
    lots_dec = SC.lots_plan19(plan_structure=False)
    sim_dec = simulate(net, lots_dec, T=T, rule="fifo")
    hf.append(dict(key="decentral", title="Децентрализованно: каждая часть — своим кратчайшим путём, очередь «кто раньше»",
                   **metrics(sim_dec["arrivals"], lots_dec)))

    def delay(l, rng):
        if "КВО" in l.group and rng.random() < 0.25:
            return float(rng.integers(1, 4))
        return 0.0
    mc = []
    for seed in range(30):
        sd = simulate(net, lots, T=T, rule="fifo", routes=lp_routes, delay=delay, seed=seed)
        xv = sum(sd["arrivals"][l.name] for l in lots if l.unit == "XVI")
        mc.append(dict(mean_kvo=mean_arrival(sd["arrivals"], lots, sel_kvo),
                       xvi95=window(xv, (0.95, 0.95), total=sum(l.echelons for l in lots if l.unit == "XVI"))[1],
                       conc45=group_q(sd["arrivals"], lots, sel45)))
    xvi_base = window(sum(sim_lpr["arrivals"][l.name] for l in lots if l.unit == "XVI"), (0.95, 0.95),
                      total=sum(l.echelons for l in lots if l.unit == "XVI"))[1]
    hf[1]["xvi95"] = xvi_base
    hf.append(dict(key="delays", title="Как вторая строка + задержки готовности в КВО (25% эшелонов на 1—3 сут), 30 прогонов",
                   mean_kvo=float(np.mean([m["mean_kvo"] for m in mc])),
                   mean_kvo_p90=float(np.percentile([m["mean_kvo"] for m in mc], 90)),
                   xvi95=[int(np.min([m["xvi95"] for m in mc])), int(np.median([m["xvi95"] for m in mc])), int(np.max([m["xvi95"] for m in mc]))],
                   conc45=float(np.median([m["conc45"] for m in mc]))))
    res["human"] = dict(rows=hf, ratio_dec=hf[3]["mean_main"] / hf[0]["mean_main"],
                        ratio_rules=hf[1]["mean_main"] / hf[0]["mean_main"])
    log(f"E4: децентр./LP = {res['human']['ratio_dec']:.3f}; маршруты LP + FIFO / LP = {res['human']['ratio_rules']:.3f}")

    with open(os.path.join(ROOT, "docs", "mobilization_results.json"), "w") as f:
        json.dump({k: v for k, v in res.items() if k != "network"}, f, ensure_ascii=False, indent=1, default=float)
    with open(os.path.join(ROOT, "site", "data", "mob_1914.js"), "w") as f:
        f.write("window.MOB=")
        json.dump(res, f, ensure_ascii=False, separators=(",", ":"), default=float)
        f.write(";\n")
    log("готово")


if __name__ == "__main__":
    run()
