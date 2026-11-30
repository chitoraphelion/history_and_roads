"""Сопоставления для железнодорожных срезов 1914, 1919 и 1921 гг."""

from collections import defaultdict
import json
from pathlib import Path

import numpy as np

import core
from run import GROUPS, W
from scenarios import FAMINE_NEED_1921

OUTPUT = Path(__file__).resolve().parents[1] / "docs/rail_experiments.json"
CAPACITY_SCALES = (0.75, 1.0, 1.5)
GRAIN_SCALES = (0.75, 1.0, 1.25)
SIBERIA = GROUPS["siberia"][1]
TULA = ("tula", "baranovichi", "A", None)
PINSK = ("pinsk", "kovel", "A", None)
SIBERIAN_ALTERNATIVE = ("kazan", "ekaterinburg", "D", None)
SYZRAN = ("syzran", "samara")
SIMBIRSK = ("simbirsk", "ufa")
ARZAMAS = ("arzamas", "kanash")


def grain_limits(net, stock_scale):
    """Граница при первоочередном пропуске хлеба и свободном выборе поставщика."""
    supply, demand, _ = core.supply_demand(net.year)["grain"]
    offer = {n: v * W * stock_scale for n, v in supply.items()}
    need = {n: v * W for n, v in demand.items()}
    by_zone = defaultdict(lambda: [0.0, 0.0])
    for node, zone in zip(net.ids, core.zones(net)):
        by_zone[zone][0] += offer.get(node, 0)
        by_zone[zone][1] += need.get(node, 0)
    total = sum(need.values())
    product = min(sum(offer.values()), total)
    reachable = sum(min(q, r) for q, r in by_zone.values())
    delivered = core.maxflow(net, list(offer), list(need), src_cap=offer, snk_cap=need)["value"]
    assert -1e-6 <= delivered <= reachable + 1e-6 <= product + 2e-6
    return dict(need=total, delivered=delivered,
                no_grain=max(0.0, total - product),
                unavailable=max(0.0, product - reachable),
                lines=max(0.0, reachable - delivered))


def distance(net, source, sink):
    _, pred = core.shortest(net, net.km)
    s, t = net.idx[source], net.idx[sink]
    edges = {(u, v): net.km[i] for i, (u, v, _) in enumerate(net.arcs)}
    length, path = 0.0, [t]
    while t != s:
        u = int(pred[s, t])
        if u < 0:
            return None, []
        length += edges[u, t]
        t = u
        path.append(t)
    return round(length), [core.RAIL_NODES[net.ids[i]][0] for i in reversed(path)]


def corridor(net, source, sink):
    result = core.maxflow(net, [source], [sink])
    km, path = distance(net, source, sink)
    return dict(capacity=result["value"], km=km, path=path)


def western_projects():
    projects = {"base": (), "tula": (TULA,), "pinsk": (PINSK,), "both": (TULA, PINSK)}
    out = {}
    for name, added in projects.items():
        for closure, blocked in (("normal", ()), ("brest", (("brest", "kovel"),))):
            net = core.build_net(1914, extra_corridors=added, blocked=blocked)
            out[f"{name}_{closure}"] = {
                "tula": corridor(net, "tula", "baranovichi"),
                "pinsk": corridor(net, "pinsk", "kovel"),
                "through": corridor(net, "tula", "kovel"),
            }
    return out


def eastern_corridors():
    west = {}
    for name, blocked in (
        ("both", ()), ("without_new", (ARZAMAS,)),
        ("without_old", (("ruzaevka", "kanash"),)), ("without_bridge", (("kanash", "kazan"),)),
    ):
        west[name] = corridor(core.build_net(1919, blocked=blocked), "kazan", "msk")
    volga = {}
    for name, blocked in (
        ("both", ()), ("without_simbirsk", (SIMBIRSK,)),
        ("without_syzran", (SYZRAN,)), ("without_both", (SIMBIRSK, SYZRAN)),
    ):
        volga[name] = corridor(core.build_net(1921, blocked=blocked), "ufa", "penza")
    return {"moscow_kazan": west, "volga": volga}


def queue(load, tracks, locomotives):
    """Сколько вагонов в пересчёте на груз остаётся к концу каждого дня."""
    assert len(load) == len(tracks) == len(locomotives)
    pending = 0.0
    waiting, dispatched = [], []
    for incoming, track_limit, engine_limit in zip(load, tracks, locomotives):
        pending += incoming
        sent = min(pending, track_limit, engine_limit)
        pending -= sent
        assert pending >= -1e-9
        waiting.append(pending)
        dispatched.append(sent)
    assert abs(sum(dispatched) + pending - sum(load)) < 1e-8
    positive = [i + 1 for i, q in enumerate(waiting) if q > 1e-8]
    return dict(waiting=waiting, dispatched=dispatched, peak=max(waiting), last_queue=max(positive, default=0))


def volga_queue():
    # Единица — обычный суточный вывоз в опыте. Она не оценивает
    # ни наличие паровозов, ни перевозки в документированную неделю 1919 г.
    smooth, pulse = [0.8] * 21, [1.6] * 7 + [0.4] * 14
    normal = [1.0] * 21
    weak = [0.5] * 7 + [1.0] * 14
    assert np.isclose(sum(smooth), sum(pulse))
    return {
        "smooth": queue(smooth, normal, normal),
        "pulse": queue(pulse, normal, normal),
        "less_traction": queue(pulse, normal, weak),
        "more_tracks": queue(pulse, [1.5] * 21, weak),
        "track_block": queue(pulse, weak, normal),
        "track_bypass": queue(pulse, [0.8] * 7 + [1.0] * 14, normal),
    }


def relief_limits():
    offers, _, _ = core.supply_demand(1921)["grain"]
    estimated = {k: offers.get(k, 0) * W for k in SIBERIA}
    need = {k: v * W for k, v in FAMINE_NEED_1921.items()}
    offers_by_scenario = (0.25, 0.5, 1.0, 2.0)
    out = {}
    for name, scale, extra in (
        ("base", 1.0, ()), ("more_trains", 1.5, ()),
        ("kazan_route", 1.0, (SIBERIAN_ALTERNATIVE,)),
    ):
        net = core.build_net(1921, scale, extra_corridors=extra)
        limit = core.maxflow(net, SIBERIA, list(need), snk_cap=need)
        out[name] = {
            "line_limit": limit["value"],
            "cut": [[core.RAIL_NODES[a][0], core.RAIL_NODES[b][0], c] for a, b, c in limit["cut"]],
            "delivery": [
                core.maxflow(net, SIBERIA, list(need), src_cap={k: v * stock for k, v in estimated.items()},
                             snk_cap=need)["value"] for stock in offers_by_scenario
            ],
        }
    return dict(need=sum(need.values()), offer=sum(estimated.values()), stock_scales=offers_by_scenario, cases=out)


def main():
    limits = {}
    for year in (1914, 1919, 1921):
        limits[year] = [
            dict(capacity_scale=c, stock_scale=q, **grain_limits(core.build_net(year, c), q))
            for c in CAPACITY_SCALES for q in GRAIN_SCALES
        ]
    data = dict(
        limits=limits,
        open_front=grain_limits(core.build_net(1919, unify=True), 1.0),
        western=western_projects(), eastern=eastern_corridors(),
        queue=volga_queue(), relief=relief_limits(),
    )
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
