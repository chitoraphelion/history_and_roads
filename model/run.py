"""Полный прогон: 1914 / 1919 / 1921 → site/data/model_YYYY.js + docs/results.json."""
import json
import math
import os
import sys

import numpy as np

import core
import scenarios as SC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W = core.MT_PER_YEAR_TO_WAGONS_DAY
TARGET_KM = {"grain": 1250.0, "coal": 1000.0}  # средняя дальность 1914 (между нижней границей ~1050/860 и γ→0)

GROUPS = {
    "south": ("Юг: Новороссия, Левобережье, Дон, Кубань",
              "dolinskaya znamenka birzula sinelnikovo melitopol dzhankoy poltava kremenchug kupyansk lozovaya "
              "kazatin zhmerinka millerovo likhaya tikhoretskaya ekaterinodar armavir minvody bender".split()),
    "blackearth": ("Центральное Черноземье",
                   "kursk voronezh tambov kozlov yelets orel liski balashov povorino rtishchevo ryazhsk".split()),
    "volga": ("Поволжье и Приуралье",
              "samara saratov syzran simbirsk kamyshin tsaritsyn uralsk orenburg ufa chelyabinsk penza ruzaevka".split()),
    "siberia": ("Западная Сибирь", "kurgan petropavlovsk omsk barnaul novonikolaevsk".split()),
    "donbass": ("Донбасс", "yuzovka debaltsevo lugansk".split()),
    "capitals": ("Москва + Петроград", ["msk", "spb"]),
}


def od_to_idx(net, od, scale):
    return {(net.idx[s], net.idx[d]): v * scale for (s, d), v in od.items() if s != d}


def military_od(year):
    od = {}
    if year != 1919:
        return od
    for side, m in SC.MILITARY_1919.items():
        for s, ws in m["sources"].items():
            for d, wd in m["sinks"].items():
                if s != d:
                    od[(s, d)] = od.get((s, d), 0) + m["total"] * ws * wd
    return od


def fit_distance_decay():
    net = core.build_net(1914)
    D, P = core.shortest(net)
    K = core.path_km_matrix(net, D, P)
    sd = core.supply_demand(1914)
    return {k: core.calibrate_gamma(net, sd[k][0], sd[k][1], target, D, K)
            for k, target in TARGET_KM.items()}


def per_dir(net, X):
    """Дуговые массивы → по рёбрам [a→b, b→a]."""
    out = {}
    for i, (a, b, e) in enumerate(net.arcs):
        edge = net.edges[e]
        d = 0 if net.ids[a] == edge["u"] else 1
        out.setdefault(e, [0.0, 0.0])
        out[e][d] = float(X[i])
    return out


def run_year(year, kappa, gam):
    net = core.build_net(year, kappa)
    D, P = core.shortest(net)
    K = core.path_km_matrix(net, D, P)
    sd = core.supply_demand(year)
    odk, reps, ods = {}, {}, {}
    for k in ("grain", "coal"):
        q, r, local = sd[k]
        od, rep = core.gravity(net, q, r, gam[k], D)
        rep["local"] = sum(local.values())
        rep["mean_km"] = core.mean_km(od, net, K) if od else 0.0
        reps[k] = rep
        ods[k] = od
        odk[k] = od_to_idx(net, od, W)
    mod_all = military_od(year)
    # военные пары только внутри связной группы своего режима; отрезанные учитываем отдельно
    lab = core.zones(net)
    mod = {(s, d): v for (s, d), v in mod_all.items() if lab[net.idx[s]] == lab[net.idx[d]]}
    mil_isolated = sum(mod_all.values()) - sum(mod.values())
    odk["mil"] = od_to_idx(net, mod, 1.0)
    ods["mil"] = mod

    ue = core.frank_wolfe(net, odk, "UE", max_iter=3000, tol=1e-5)
    so = core.frank_wolfe(net, odk, "SO", max_iter=3000, tol=1e-5)
    lp = core.stationary_lp(net, odk)
    print(f"{year}: UE iters={ue['iters']} gap={ue['gaps'][-1]:.1e} TC={ue['TC']:.0f};"
          f" SO iters={so['iters']} gap={so['gaps'][-1]:.1e} TC={so['TC']:.0f}; PoA={ue['TC']/so['TC']:.4f};"
          f" LP unmet={lp['U']:.0f}", file=sys.stderr)

    # ---------- рёбра
    edges = []
    flows = {m: {k: per_dir(net, r["X"][ki]) for ki, k in enumerate(core.COMMODITIES)}
             for m, r in (("UE", ue), ("SO", so), ("LP", lp))}
    times = {"UE": per_dir(net, ue["t"]), "SO": per_dir(net, so["t"]), "LP": per_dir(net, net.t0)}
    lam = per_dir(net, lp["lam"])
    dval = per_dir(net, lp["deliv_value"])
    for e in net.edges:
        i = e["id"]
        rec = dict(id=i, u=e["u"], v=e["v"], cls=e["cls"], km=round(e["km"]), t0=round(e["t0"], 3),
                   cap=round(e["cap"], 1), closed=bool(e["closed"]), note=e["note"],
                   flinks=e["f_link"])
        for m in ("UE", "SO", "LP"):
            rec[m] = {k: [round(x, 2) for x in flows[m][k].get(i, [0, 0])] for k in core.COMMODITIES}
            rec["t" + m] = [round(x, 3) for x in times[m].get(i, [e["t0"], e["t0"]])]
        rec["lam"] = [round(x, 3) for x in lam.get(i, [0, 0])]
        rec["dval"] = [round(x, 3) for x in dval.get(i, [0, 0])]
        edges.append(rec)

    # ---------- узлы
    nodes = []
    for nid, (name, lat, lon, _) in core.RAIL_NODES.items():
        rec = dict(id=nid, name=name, lat=lat, lon=lon, regime=core.regime_of(year, nid),
                   pop=round(core.node_pop(year, nid)))
        for k in ("grain", "coal"):
            q, r, _ = sd[k]
            rec[k + "Q"] = round(q.get(nid, 0) * W, 1)
            rec[k + "R"] = round(r.get(nid, 0) * W, 1)
            bs = reps[k]["by_sink"].get(nid)
            rec[k + "Alloc"] = round(bs["alloc"] * W, 1) if bs else 0.0
        nodes.append(rec)
    node_by = {n["id"]: n for n in nodes}
    for (k, s, d), v in lp["unmet"].items():
        if k != "mil":
            node_by[d][k + "UnmetLP"] = round(node_by[d].get(k + "UnmetLP", 0) + v, 1)
    for (s, d), v in mod_all.items():
        node_by[s]["milQ"] = round(node_by[s].get("milQ", 0) + v, 1)
        node_by[d]["milR"] = round(node_by[d].get("milR", 0) + v, 1)
        if (s, d) not in mod:
            node_by[d]["milIsolated"] = round(node_by[d].get("milIsolated", 0) + v, 1)
    for (k, s, d), v in lp["unmet"].items():
        if k == "mil":
            node_by[d]["milUnmetLP"] = round(node_by[d].get("milUnmetLP", 0) + v, 1)

    # ---------- max-flow / min-cut
    gQ, gR, _ = sd["grain"]
    mf = []

    def add_mf(key, title, srcs, snks, need=None):
        r = core.maxflow(net, srcs, snks)
        mf.append(dict(key=key, title=title, value=round(r["value"], 1), need=None if need is None else round(need, 1),
                       cut=[[a, b, round(c, 1)] for a, b, c in r["cut"]], term=_term(r)))

    cap_need = sum(gR.get(k, 0) for k in ("msk", "spb")) * W
    all_src = [k for k in gQ]
    add_mf("grain_all", "Все зерновые районы года → Москва + Петроград", all_src, ["msk", "spb"], cap_need)
    for g in ("south", "blackearth", "volga", "siberia"):
        add_mf(g, GROUPS[g][0] + " → Москва + Петроград", GROUPS[g][1], ["msk", "spb"], cap_need)
    add_mf("donbass", "Донбасс → Москва + Петроград", GROUPS["donbass"][1], ["msk", "spb"],
           (sd["coal"][1].get("msk", 0) + sd["coal"][1].get("spb", 0)) * W)
    # с ограничениями источников/стоков (Q, R года) — сколько хлеба столицы могут получить максимум
    r = core.maxflow(net, all_src, ["msk", "spb"], src_cap={k: v * W for k, v in gQ.items()},
                     snk_cap={k: gR.get(k, 0) * W for k in ("msk", "spb")})
    mf.append(dict(key="grain_capped", title="Все зерновые районы → столицы, с ограничением по излишкам (Q) и потребности (R)",
                   value=round(r["value"], 1), need=round(cap_need, 1),
                   cut=[[a, b, round(c, 1)] for a, b, c in r["cut"]], term=_term(r)))

    if year == 1921:
        fam = {k: v * W for k, v in SC.FAMINE_NEED_1921.items()}
        famine_need = sum(fam.values())
        sib = GROUPS["siberia"][1]
        for key, title, srcs, scap in (
                ("famine_all", "Все районы с излишком → районы голода (зерна сколько угодно)", all_src, None),
                ("famine_siberia", "Западная Сибирь → районы голода (зерна сколько угодно)", sib, None),
                ("famine_siberia_q", "Западная Сибирь → районы голода (при заданных излишках Q)", sib,
                 {k: gQ.get(k, 0) * W for k in sib})):
            r = core.maxflow(net, srcs, list(fam), src_cap=scap, snk_cap=fam)
            mf.append(dict(key=key, title=title, value=round(r["value"], 1),
                           need=round(famine_need, 1), cut=[[a, b, round(c, 1)] for a, b, c in r["cut"]], term=_term(r)))

    # ---------- задержка исполнительного звена (1919): время доставки от баз к фронтовым станциям
    delays = {}
    if year == 1919:
        for side, m in SC.MILITARY_1919.items():
            tot = tff = tue = 0.0
            for s, ws in m["sources"].items():
                for d, wd in m["sinks"].items():
                    if s == d or not np.isfinite(D[net.idx[s], net.idx[d]]):
                        continue
                    w = ws * wd
                    tot += w
                    tff += w * D[net.idx[s], net.idx[d]]
                    tue += w * K[net.idx[s], net.idx[d]]
            delays[side] = dict(days_free=round(tff / tot, 2), km=round(tue / tot))

    # ---------- метрики
    def deliv(k):
        return sum(v for (s, d), v in odk[k].items())
    metrics = dict(
        year=year, kappa=kappa, cap_factor=SC.YEARS[year]["cap_factor"],
        PoA=ue["TC"] / so["TC"], TC_UE=ue["TC"], TC_SO=so["TC"],
        TC_LP_t0=lp["TC0"], TC_LP_tau=lp["TCtau"], LP_unmet=lp["U"],
        UE_iters=ue["iters"], SO_iters=so["iters"], UE_gap=ue["gaps"][-1], SO_gap=so["gaps"][-1],
        ue_max_vc=float((ue["y"] / net.cap).max()), so_max_vc=float((so["y"] / net.cap).max()),
        km_open=round(sum(e["km"] for e in net.edges if not e["closed"])),
        km_closed=round(sum(e["km"] for e in net.edges if e["closed"])),
        commodities={},
    )
    for k in ("grain", "coal"):
        rep = reps[k]
        unmet_lp = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == k)
        global_short = max(rep["need"] - rep["supply"], 0.0) * W
        metrics["commodities"][k] = dict(
            need=rep["need"] * W, supply=rep["supply"] * W, local=rep["local"] * W,
            short_product=rep["rationed_short"] * W, unsold=rep["unsold"] * W,
            global_short=global_short, isolation=max(rep["rationed_short"] * W - global_short, 0.0),
            assigned=deliv(k), unmet_network=unmet_lp, delivered=deliv(k) - unmet_lp,
            mean_km=rep["mean_km"])
    unmet_mil = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == "mil")
    metrics["commodities"]["mil"] = dict(need=deliv("mil") + mil_isolated, assigned=deliv("mil"),
                                         isolation=mil_isolated, unmet_network=unmet_mil,
                                         delivered=deliv("mil") - unmet_mil)
    sens = []
    for f in (0.7, 0.5):
        nets = core.build_net(year, kappa * f)
        a = core.frank_wolfe(nets, odk, "UE", max_iter=3000, tol=1e-5)
        b = core.frank_wolfe(nets, odk, "SO", max_iter=3000, tol=1e-5)
        sens.append(dict(kappa_factor=f, PoA=a["TC"] / b["TC"], ue_max_vc=float((a["y"] / nets.cap).max())))
    metrics["poa_sensitivity"] = sens
    cap_alloc = sum(reps["grain"]["by_sink"].get(k, {}).get("alloc", 0) for k in ("msk", "spb")) * W
    cap_unmet = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == "grain" and d in ("msk", "spb"))
    metrics["capitals_grain"] = dict(need=cap_need, alloc=cap_alloc, delivered=cap_alloc - cap_unmet)
    metrics["groups"] = {k: sorted(([round(g["Q"] * W), round(g["R"] * W), g["regimes"]]
                                    for g in reps[k]["groups"].values() if g["Q"] + g["R"] > 1e-3),
                                   key=lambda x: -(x[0] + x[1])) for k in ("grain", "coal")}
    if year == 1919:
        metrics["unified"] = counterfactual_unified(year, kappa, gam)
    gaps = {"UE": _thin(ue["gaps"]), "SO": _thin(so["gaps"])}
    top_od = {k: sorted(([s, d, round(v * (W if k != "mil" else 1), 1)] for (s, d), v in ods[k].items()),
                        key=lambda x: -x[2])[:25] for k in core.COMMODITIES}
    return dict(year=year, meta=SC.YEARS[year], nodes=nodes, edges=edges, maxflow=mf, metrics=metrics,
                gaps=gaps, delays=delays, top_od=top_od,
                regimes={k: v for k, v in SC.REGIMES.items()})


def _term(r):
    return [[a, b, (None if c == float("inf") else round(c, 1))] for a, b, c in r.get("term", [])]


def counterfactual_unified(year, kappa, gam):
    """Та же сеть, те же Q/R и деградация, но фронты/границы открыты и вся территория — одна торговая зона."""
    net = core.build_net(year, kappa, unify=True)
    D, _ = core.shortest(net)
    sd = core.supply_demand(year)
    odk, res = {}, {}
    for k in ("grain", "coal"):
        q, r, _ = sd[k]
        od, rep = core.gravity(net, q, r, gam[k], D)
        odk[k] = od_to_idx(net, od, W)
        res[k] = rep
    odk["mil"] = od_to_idx(net, military_od(year), 1.0)  # военная нагрузка та же, что в факте
    lp = core.stationary_lp(net, odk)
    out = {}
    for k in ("grain", "coal"):
        un = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == k)
        assigned = sum(odk[k].values())
        out[k] = dict(short_product=res[k]["rationed_short"] * W, unmet_network=un, delivered=assigned - un)
    alloc = sum(res["grain"]["by_sink"].get(k, {}).get("alloc", 0) for k in ("msk", "spb")) * W
    un = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == "grain" and d in ("msk", "spb"))
    out["capitals_grain_delivered"] = alloc - un
    out["max_util"] = float((lp["y"] / net.cap).max())
    out["mil_unmet_network"] = sum(v for (kk, s, d), v in lp["unmet"].items() if kk == "mil")
    return out


def _thin(g):
    idx = sorted(set([0] + [int(x) for x in np.unique(np.logspace(0, math.log10(max(len(g), 1)), 80).astype(int) - 1)]
                     + [len(g) - 1]))
    return [[i + 1, g[i]] for i in idx if 0 <= i < len(g)]


def main():
    kappa = 1.0  # Пропускную способность задаём отдельно от спроса.
    gam = fit_distance_decay()
    print(f"capacity scale={kappa:.1f}; distance decay={gam}", file=sys.stderr)
    out = {}
    for y in (1914, 1919, 1921):
        res = run_year(y, kappa, gam)
        res["calib"] = dict(kappa=kappa, gamma=gam, target_km=TARGET_KM)
        out[y] = res
    os.makedirs(os.path.join(ROOT, "site", "data"), exist_ok=True)
    for y, res in out.items():
        with open(os.path.join(ROOT, "site", "data", f"model_{y}.js"), "w") as f:
            f.write(f"window.MODEL=window.MODEL||{{}};window.MODEL[{y}]=")
            json.dump(res, f, ensure_ascii=False, separators=(",", ":"), default=float)
            f.write(";\n")
    summ = {y: dict(metrics=r["metrics"], maxflow=r["maxflow"], delays=r["delays"], calib=r["calib"])
            for y, r in out.items()}
    with open(os.path.join(ROOT, "docs", "results.json"), "w") as f:
        json.dump(summ, f, ensure_ascii=False, indent=1, default=float)


if __name__ == "__main__":
    main()
