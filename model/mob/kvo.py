"""Казанский военный округ, 1914: простая модель «готовность + очередь на линии + путь» и её проверка.

Вопрос: что определило день, когда корпуса округа оказались в районе сосредоточения, и насколько вывод
зависит от неточности исходных данных.

Три расчёта для каждого корпуса (один и тот же решатель engine.lp_concentration):
  A «готовность и путь» — корпус один, линии и выгрузка без ограничений: день готовности + расстояние / скорость;
  B «корпус один на сети» — действительные ёмкости участков, других перевозок нет;
  C «вся сеть»          — все армии и фоновые перевозки (сценарий scenario1914.lots_plan19).
Разность B − A — очередь на собственных линиях корпуса, C − B — помехи от чужих перевозок.

Устойчивость: (1) по одному параметру за раз, (2) совместный случайный перебор (Монте-Карло) на полной сети.

Запуск:  python kvo.py base | oat | mc [N] | all      → docs/kvo_model.json
"""
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

import scenario1914 as SC
from engine import Lot, lp_concentration, simulate, window

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "docs", "kvo_model.json")
T = 50
CORPS = {"XVI": "Люблин", "XXIV": "Проскуров"}
M_OFFENSIVE = 24        # 10 (23) августа: наступление 4-й армии (Айрапетов, с. 190)
M_8ARMY = 19            # 5 (18) августа: 8-я армия начала наступление без XXIV корпуса (Герасимов, т. 1, с. 485)

# Базовые значения и диапазоны неопределённости (обоснование — в отчёте, раздел «Устойчивость»)
BASE = dict(speed=250.0, ech=1.0, cap=1.0, cap_east=1.0, kvo_shift=0, oth_shift=0, bg=True, unload=1.0, load=0, seed=None,
            cap_noise=0.0)
RANGES = dict(
    speed=(200.0, 325.0),      # км/сут: Ушаков, с. 84 — 265—325 «в наилучшем случае»; ниже — допуск на простои
    ech=(0.8, 1.3),            # число эшелонов: «3 корпуса = 300» (Ушаков, с. 112) против «корпус = 150» (с. 71)
    cap=(0.7, 1.3),            # ёмкость линий западнее Москвы и на юге
    cap_east=(0.7, 1.3),       # ёмкость собственных линий округа и других восточных дорог (независимо от cap)
    kvo_shift=(-1, 3),         # сдвиг готовности частей округа, сут (плановые сроки; беспорядки запасных — Казаков)
    oth_shift=(-1, 2),         # сдвиг готовности остальных войск
    unload=(0.5, 2.0),         # ёмкость выгрузки у Люблина и Холма
)
EAST_ROADS = ("mkzhd", "syzvyaz", "samzlat", "ryazural", "yugovost", "perm", "severnye", "tashkent")
# Вариант пунктов посадки: по районам квартирования (Зайончковский, с. 108), а не по наряду 1909 г.
SPLIT = {"XVI к., 41 пд": ("kazan", "simbirsk"), "XVI к., 47 пд": ("saratov", "tsaritsyn"),
         "XXIV к., 48 пд": ("samara", "orenburg"), "XXIV к., 49 пд": ("perm", "vyatka")}


def build(p, only=None, free=False):
    """Партии и сеть для набора параметров p. only — оставить один корпус; free — без ограничений ёмкости."""
    L = SC.lots_plan19(siberia=p["bg"], turkestan=p["bg"])
    if p["load"]:
        out = []
        for l in L:
            if l.name in SPLIT:
                for i, o in enumerate(SPLIT[l.name]):
                    n = l.echelons // 2 + (l.echelons % 2 if i == 0 else 0)
                    out.append(Lot(f"{l.name} ({SC.name(o)})", l.unit, o, l.dest, n, l.ready, l.plan, group=l.group,
                                   forbid_roads=l.forbid_roads))
            else:
                out.append(l)
        L = out
    for l in L:
        if l.background:
            continue
        l.echelons = max(1, int(round(l.echelons * p["ech"])))
        d = p["kvo_shift"] if "КВО" in l.group else p["oth_shift"]
        l.ready = (max(1, l.ready[0] + d), max(1, l.ready[1] + d))
    if only:
        L = [l for l in L if l.unit == only]
    net = SC.network(speed=p["speed"])
    rng = np.random.default_rng(p["seed"]) if p.get("cap_noise") else None
    noise = {r: float(np.exp(rng.normal(0, p["cap_noise"]))) for r in sorted(SC.ROADS)} if rng is not None else {}
    for s in net.sections:
        f = 100.0 if free else (p["cap_east"] if s.road in EAST_ROADS else p["cap"]) * noise.get(s.road, 1.0)
        net.cap_override[(s.u, s.v)] = f * net.cap_override.get((s.u, s.v), 1.0)
    net.unload = {} if free else {k: v * p["unload"] for k, v in net.unload.items()}
    return L, net


def corps_profile(arr, L, unit):
    lots = [l for l in L if l.unit == unit]
    return sum(arr[l.name] for l in lots), sum(l.echelons for l in lots)


def stats(arr, L, unit):
    prof, n = corps_profile(arr, L, unit)
    cum = np.cumsum(prof) / n
    days = np.arange(1, len(prof) + 1)
    w5, w95 = window(prof, total=n)
    c = np.cumsum(prof)
    hit = lambda x: int(np.searchsorted(c, x - 1e-6)) + 1 if c[-1] >= x - 1e-6 else None
    first = hit(0.5)                  # день, в который выгружен первый эшелон (≥ 0,5 эшелона в дробном графике)
    last = hit(n - 0.5)               # день, в который выгружен последний эшелон
    return dict(n=n, first=first, d5=w5, d95=w95, last=last, mean=round(float((prof * days).sum() / max(prof.sum(), 1e-9)), 2),
                by_m24=round(float(cum[M_OFFENSIVE - 2]), 4),      # доля выгруженных до начала дня М24 (дни М1—М23)
                by_m19=round(float(cum[M_8ARMY - 2]), 4), cum=[round(float(x), 4) for x in cum])


def ladder(p, full=True):
    """Три расчёта A, B, C для обоих корпусов."""
    out = {}
    for unit in CORPS:
        La, na = build(p, only=unit, free=True)
        Lb, nb = build(p, only=unit)
        out[unit] = dict(A=stats(lp_concentration(na, La, T=T)["arrivals"], La, unit),
                         B=stats(lp_concentration(nb, Lb, T=T)["arrivals"], Lb, unit))
    if full:
        L, net = build(p)
        lp = lp_concentration(net, L, T=T)
        for unit in CORPS:
            out[unit]["C"] = stats(lp["arrivals"], L, unit)
        out["_lots"] = lot_rows(lp["arrivals"], L, net)
        out["_lotlast"] = lot_last(lp, L)
    return out


def _hit(prof, x):
    c = np.cumsum(prof)
    return int(np.searchsorted(c, x - 1e-6)) + 1 if c[-1] >= x - 1e-6 else None


def lot_rows(arr, L, net):
    rows = []
    for l in L:
        if "КВО" not in l.group:
            continue
        r = net.routes(l.origin, l.dest, 1, l.forbid_roads)[0]
        rows.append(dict(name=l.name, unit=l.unit, group=l.group, origin=SC.name(l.origin), dest=SC.name(l.dest),
                         echelons=l.echelons, ready=list(l.ready), plan=list(l.plan) if l.plan else None,
                         km=round(net.route_km(r)), model=list(window(arr[l.name], total=l.echelons)),
                         first=_hit(arr[l.name], 0.5), last=_hit(arr[l.name], l.echelons - 0.5)))
    return rows


# ------------------------------------------------------------------ базовый расчёт и рисунки
def trajectories(p, unit):
    """График движения эшелонов корпуса (корпус один на сети, очередь «кто раньше готов»)."""
    L, net = build(p, only=unit)
    sim = simulate(net, L, T=T)
    dt = net.dt
    out = []
    for tr in sim["trains"]:
        l = L[tr["lot"]]
        route = tr["route"]
        total = net.route_km(route)
        left = total
        pts = [[round(tr["ready"] * dt + 1, 2), round(left)]]
        for (u, v), (s0, s1) in zip(zip(route[:-1], route[1:]), tr["log"]):
            pts.append([round(s0 * dt + 1, 2), round(left)])
            left -= net.G[u][v]["km"]
            pts.append([round(s1 * dt + 1, 2), round(max(left, 0))])
        out.append(dict(lot=l.name, pts=pts))
    return dict(trains=out, stats=stats(sim["arrivals"], L, unit),
                lots=[dict(name=l.name, origin=SC.name(l.origin), km=round(net.route_km(net.routes(l.origin, l.dest, 1, l.forbid_roads)[0])),
                           ready=list(l.ready), echelons=l.echelons) for l in L])


def lift_table(p):
    """Сколько суток участок «поднимает» эшелоны XVI и XXIV корпусов, проходящие по нему (эшелоны / поездов в сутки).
    Сверка с Ушаковым, с. 113—114: «более 40 эшелонов при 6 парах — не ранее 7 суток»."""
    L, net = build(p)
    secs = [("Казань — Рузаевка", ("kazan", "ruzaevka")), ("Рузаевка — Рязань", ("ruzaevka", "ryazan")),
            ("Сызрань — Пенза", ("syzran", "penza")), ("Пенза — Ряжск", ("penza", "ryazhsk")), ("Пермь — Вятка", ("perm", "vyatka"))]
    out = []
    for title, (u, v) in secs:
        cap = net.cap(net.G[u][v]["k"], 20)
        users = [l for l in L if l.unit in CORPS and any({a, b} == {u, v} for a, b in
                 zip(*(lambda r: (r[:-1], r[1:]))(net.routes(l.origin, l.dest, 1, l.forbid_roads)[0])))]
        n = sum(l.echelons for l in users)
        out.append(dict(line=title, pairs=cap, echelons=n, days=round(n / cap, 1), lots=[l.name for l in users]))
    return out


def whatif(p):
    """Что сдвинуло бы сроки корпусов: рычаги на полной сети."""
    def run(pp, cand=None, mvo=False):
        L, net = build(pp)
        if mvo:
            for l in L:
                if l.unit in CORPS:
                    l.ready = SC.R_MVO_PARKS if ("парки" in l.name or "тылы" in l.name) else SC.R_MVO
        if cand:
            for key, f in SC.CANDIDATES[cand]["scale"].items():
                net.cap_override[key] = net.cap_override.get(key, net.cap_override.get(key[::-1], 1.0)) * f
        lp = lp_concentration(net, L, T=T)
        return {u: {k: v for k, v in stats(lp["arrivals"], L, u).items() if k != "cum"} for u in CORPS}
    v = [("base", "Как в 1914 г. (расчёт на всей сети)", run(p)),
         ("kazan_x2", "Линия Казань—Рузаевка—Рязань усилена вдвое", run(p, "C4")),
         ("east_x2", "Три восточных усиления Упвосо (Сызрано-Вяземская, Раненбург—Смоленск, Казань—Рязань) вдвое", run(p, "C9")),
         ("all_x10", "Все линии без ограничений", run(dict(p, cap=10.0, cap_east=10.0, unload=10.0))),
         ("speed325", "Поезда идут 325 км в сутки вместо 250", run(dict(p, speed=325.0))),
         ("ready_m2", "Корпуса округа готовы на двое суток раньше", run(dict(p, kvo_shift=-2))),
         ("ready_mvo", "Корпуса округа готовы в сроки Московского округа (войска 5—7, парки 8—10)", run(p, mvo=True)),
         ("ready_mvo_east", "То же и три восточных усиления Упвосо", run(p, "C9", mvo=True)),
         ("ready_mvo_x10", "То же и все линии без ограничений", run(dict(p, cap=10.0, cap_east=10.0, unload=10.0), mvo=True))]
    return [dict(key=k, title=t, corps=c) for k, t, c in v]


def fifo_check(p):
    """Без «идеального диспетчера»: каждая часть кратчайшим путём, на участках очередь «кто раньше пришёл»."""
    L, net = build(p)
    sim = simulate(net, L, T=T + 20)
    return {u: {k: v for k, v in stats(sim["arrivals"], L, u).items() if k != "cum"} for u in CORPS}


def base():
    p = dict(BASE)
    lad = ladder(p)
    lad.pop("_lotlast")
    return dict(ladder=lad, lots=lad.pop("_lots"), traj={u: trajectories(p, u) for u in CORPS}, lift=lift_table(p),
                whatif=whatif(p), fifo=fifo_check(p))


# ------------------------------------------------------------------ устойчивость
def slim(lad):
    return {u: {k: {m: v[m] for m in ("first", "d95", "last", "mean", "by_m24", "by_m19")} for k, v in lad[u].items()} for u in CORPS}


def lot_last(lp, L):
    """День выгрузки последнего эшелона каждой партии XVI и XXIV корпусов (шаг В)."""
    out = {}
    for l in L:
        if l.unit in CORPS:
            c = np.cumsum(lp["arrivals"][l.name])
            out[l.name] = int(np.searchsorted(c, l.echelons - 0.5 - 1e-6)) + 1 if c[-1] >= l.echelons - 0.5 - 1e-6 else None
    return out


def run_one(args):
    label, p = args
    t0 = time.time()
    try:
        lad = ladder(p)
        lad.pop("_lots")
        lots = lad.pop("_lotlast")
        f = fifo_check(p)
        for u in CORPS:
            lad[u]["F"] = f[u]
        return dict(label=label, p={k: v for k, v in p.items()}, res=slim(lad), lots=lots, sec=round(time.time() - t0))
    except Exception as e:            # недостижимый расчёт не должен ронять серию
        return dict(label=label, p=p, error=str(e))


def oat_cases():
    cases = []
    for k, (lo, hi) in RANGES.items():
        cases += [(f"{k}=lo", dict(BASE, **{k: lo})), (f"{k}=hi", dict(BASE, **{k: hi}))]
    cases += [("bg=off", dict(BASE, bg=False)), ("load=quarters", dict(BASE, load=1))]
    return cases


def mc_cases(n, seed=1914):
    rng = np.random.default_rng(seed)
    cases = []
    for i in range(n):
        p = dict(BASE)
        for k, (lo, hi) in RANGES.items():
            p[k] = int(rng.integers(lo, hi + 1)) if k.endswith("shift") else float(rng.uniform(lo, hi))
        p["bg"] = bool(rng.random() < 0.5)
        p["load"] = int(rng.random() < 0.5)
        p["cap_noise"] = 0.1          # независимый разброс ёмкости по дорогам (лог-нормальный, σ = 0,1)
        p["seed"] = int(rng.integers(1, 10**9))
        cases.append((f"mc{i}", p))
    return cases


def run_cases(cases, procs=3):
    out = []
    with Pool(procs) as pool:
        for r in pool.imap_unordered(run_one, cases):
            out.append(r)
            print(f"  {len(out)}/{len(cases)} {r['label']} {r.get('sec', r.get('error'))}", file=sys.stderr, flush=True)
    return sorted(out, key=lambda r: r["label"])


def save(key, value):
    """Записать один раздел docs/kvo_model.json, не трогая остальные (расчёты могут идти параллельно)."""
    data = json.load(open(OUT)) if os.path.exists(OUT) else {}
    data["meta"] = dict(T=T, base=BASE, ranges=RANGES, m_offensive=M_OFFENSIVE, m_8army=M_8ARMY)
    data[key] = value
    json.dump(data, open(OUT, "w"), ensure_ascii=False, indent=1)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("base", "all"):
        save("base", base())
    if what in ("oat", "rob", "all"):
        save("oat", run_cases(oat_cases()))
    if what in ("mc", "rob", "all"):
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 80
        save("mc", run_cases(mc_cases(n)))


if __name__ == "__main__":
    main()
