"""Диагностика «где узкое место»: разложение среднего дня прибытия на готовность, ход, линии и выгрузку.

Прогоны (LP, тот же горизонт и метрики, что в experiments.py):
  план / стресс × {база, без фона, выгрузка ×∞, все линии ×2, линии ×2 и выгрузка ×∞}.
Выход: docs/mobilization_diagnostics.json
"""
import json
import os
import sys

import experiments as E
import scenario1914 as SC
from engine import lp_concentration

ROOT = E.ROOT
sel_main = lambda l: not l.background
sel_kvo = lambda l: "КВО" in l.group
sel45 = lambda l: (not l.background) and l.group.startswith(("4-я", "5-я"))
FIELD = ("Гренадерский", "XVI", "XX", "V", "XVII", "XXV")
self45 = lambda l: (not l.background) and l.unit in FIELD


def metrics(arr, L):
    return dict(meanf45=E.mean_arrival(arr, L, self45), mean45=E.mean_arrival(arr, L, sel45),
                mean_kvo=E.mean_arrival(arr, L, sel_kvo), mean_main=E.mean_arrival(arr, L, sel_main),
                field45=E.group_q(arr, L, self45), conc45=E.group_q(arr, L, sel45),
                errors=E.errors(E.rows_of(arr, L))["все"] if all(not l.background for l in L) or True else None)


def stress(L):
    for l in L:
        if l.background or E.category(l) in ("второочередные дивизии", "кавалерия и казаки"):
            continue
        l.ready = (3, 5) if E.category(l) == "парки и тылы" else (2, 4)
    return L


def net_variant(lines=1.0, unload=True):
    net = SC.network(speed=E.SPEED)
    if lines != 1.0:
        net.cap_override = {(s.u, s.v): lines for s in net.sections}
    if not unload:
        net.unload = {}
    return net


def main():
    out = {}
    for regime in ("plan", "stress"):
        mk = (lambda **kw: stress(SC.lots_plan19(**kw))) if regime == "stress" else SC.lots_plan19
        variants = [
            ("base", mk(), net_variant()),
            ("no_background", mk(siberia=False, turkestan=False), net_variant()),
            ("unload_inf", mk(), net_variant(unload=False)),
            ("lines_x2", mk(), net_variant(lines=2.0)),
            ("lines_x2_unload_inf", mk(), net_variant(lines=2.0, unload=False)),
            ("lines_x10_unload_inf", mk(), net_variant(lines=10.0, unload=False)),
        ]
        for key, L, net in variants:
            lp = lp_concentration(net, L, T=E.T)
            m = metrics(lp["arrivals"], L)
            sat = E.saturated(net, lp)
            m["saturated"] = sorted(([SC.name(net.sections[k].u), SC.name(net.sections[k].v), len(ds)]
                                     for k, ds in sat.items()), key=lambda x: -x[2])[:8]
            out[f"{regime}/{key}"] = m
            print(f"{regime:6s} {key:22s} полевые4+5 {m['meanf45']:.2f}  4+5 {m['mean45']:.2f}  КВО {m['mean_kvo']:.2f}  "
                  f"все {m['mean_main']:.2f}  95%4+5 М{m['conc45']}  MAE {m['errors']['mae']}  нас: {m['saturated'][:4]}",
                  flush=True)
    json.dump(out, open(os.path.join(ROOT, "docs", "mobilization_diagnostics.json"), "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
