"""Сосредоточение армии по железным дорогам: поток во времени (LP) и симуляция диспетчеризации.

Единица потока — воинский эшелон (поезд). Время — шаги dt (по умолчанию полсуток) от начала дня М1.
Сеть: участки (u, v) с ёмкостью в парах поездов в сутки (= поездов в сутки в каждую сторону; суточная норма
уже круглосуточная) и длиной; время хода = длина / скорость, округлённое до шага.
Ёмкость дороги нарастает в первые дни мобилизации: cap(t) = cap_day2 → cap_full к дню day_full (линейно).
Партия (Lot) — группа эшелонов одной части: исток, сток, окно готовности, плановое окно прибытия.

  • lp_concentration — оптимум: минимум суммарного времени прибытия всех эшелонов при ёмкостях участков,
    выгрузки и готовности; маршруты — из k кратчайших путей (или один фиксированный).
  • simulate — «как исполняли»: фиксированный маршрут, очередь на участок по правилу (FIFO / приоритет),
    задержки готовности. То, что дают локальные правила без глобальной оптимизации.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import islice

import networkx as nx
import numpy as np
from scipy import sparse
from scipy.optimize import linprog


@dataclass
class Section:
    u: str
    v: str
    km: float
    road: str
    pairs: float | None = None      # воинских пар при полной готовности (переопределяет дорогу)
    note: str = ""
    src: str = ""


@dataclass
class Road:
    name: str
    day2: float                     # воинских пар на 2-й день мобилизации
    full: float                     # воинских пар при полной готовности
    day_full: int                   # день достижения полной готовности
    src: str = ""


@dataclass
class Lot:
    name: str
    unit: str
    origin: str
    dest: str
    echelons: int
    ready: tuple                    # (первый, последний) день готовности к отправлению
    plan: tuple | None = None       # плановое окно прибытия (Зайончковский), для сравнения
    priority: int = 0
    group: str = ""                 # армия / округ
    route: list | None = None
    src: str = ""
    weight: float = 1.0
    forbid_roads: tuple = ()        # дороги, которые этой партии запрещены (закрепление магистралей за армиями)
    background: bool = False        # фоновый поток (не сравнивается с планом)


@dataclass
class Network:
    sections: list
    roads: dict
    speed_km_day: float = 250.0
    dt: float = 0.5
    unload: dict = field(default_factory=dict)      # узел → эшелонов в сутки
    cap_override: dict = field(default_factory=dict)  # (u, v) → множитель (контрфакты, сбои)

    def __post_init__(self):
        self.G = nx.Graph()
        for k, s in enumerate(self.sections):
            self.G.add_edge(s.u, s.v, km=s.km, k=k)
        self.nodes = sorted(self.G.nodes)
        self.arcs = []
        for k, s in enumerate(self.sections):
            tau = max(1, int(round(s.km / (self.speed_km_day * self.dt))))
            for a, b in ((s.u, s.v), (s.v, s.u)):
                self.arcs.append((a, b, tau, k))
        self.arc_of = {(a, b): i for i, (a, b, _, _) in enumerate(self.arcs)}

    def cap(self, k, day):
        """Воинских поездов в сутки по участку k в день day (в одну сторону)."""
        s = self.sections[k]
        r = self.roads[s.road]
        full = s.pairs if s.pairs is not None else r.full
        lo = full * (r.day2 / r.full) if r.full else 0.0
        if day <= 2:
            c = lo
        elif day >= r.day_full:
            c = full
        else:
            c = lo + (full - lo) * (day - 2) / (r.day_full - 2)
        return c * self.cap_override.get((s.u, s.v), self.cap_override.get((s.v, s.u), 1.0))

    def routes(self, o, d, k=3, forbid_roads=()):
        G = self.G
        if forbid_roads:
            G = nx.Graph()
            for (u, v, dd) in self.G.edges(data=True):
                if self.sections[dd["k"]].road not in forbid_roads:
                    G.add_edge(u, v, **dd)
        try:
            paths = list(islice(nx.shortest_simple_paths(G, o, d, weight="km"), k))
        except nx.NetworkXNoPath:
            raise ValueError(f"нет пути {o}→{d}")
        best = sum(self.G[p[i]][p[i + 1]]["km"] for p in paths[:1] for i in range(len(p) - 1))
        # отбрасываем заведомо кружные (> 1.35 кратчайшего)
        keep = [p for p in paths if sum(self.G[p[i]][p[i + 1]]["km"] for i in range(len(p) - 1)) <= 1.35 * best]
        return keep

    def path_arcs(self, route):
        return [self.arc_of[(route[i], route[i + 1])] for i in range(len(route) - 1)]

    def route_km(self, route):
        return sum(self.G[route[i]][route[i + 1]]["km"] for i in range(len(route) - 1))


def release_steps(lot, dt, S):
    """Готовность равномерно по дням окна; эшелоны дня — в начале дня."""
    a, b = lot.ready
    days = list(range(a, b + 1))
    base, rem = divmod(lot.echelons, len(days))
    r = np.zeros(S)
    for i, d in enumerate(days):
        s = int(round((d - 1) / dt))
        if s < S:
            r[s] += base + (1 if i < rem else 0)
    return r


def to_days(per_step, dt, T):
    """Ряд по шагам → по дням (день d = шаги [(d-1)/dt, d/dt))."""
    spd = int(round(1 / dt))
    out = np.zeros(T)
    for s, v in enumerate(per_step):
        d = s // spd
        if d < T:
            out[d] += v
    return out


# ====================================================================== LP
def candidate_routes(net, lots, k_routes=3, fixed=False):
    return {l.name: ([l.route] if l.route else net.routes(l.origin, l.dest, 1 if fixed else k_routes, l.forbid_roads))
            for l in lots}


def lp_concentration(net: Network, lots: list, T: int = 60, k_routes: int = 3, fixed=False, extra_routes=None):
    """extra_routes: {партия: [маршруты]} — добавляются к своим кандидатам (вложенность наборов маршрутов
    при сравнении «до/после»: новая линия не должна отнимать старые обходы)."""
    dt = net.dt
    S = int(round(T / dt))
    L = len(lots)
    allowed, nodes_of = [], []
    for l in lots:
        rts = [l.route] if l.route else net.routes(l.origin, l.dest, 1 if fixed else k_routes, l.forbid_roads)
        rts = rts + [r for r in (extra_routes or {}).get(l.name, []) if r not in rts]
        arcs = set()
        nds = set()
        for r in rts:
            arcs |= set(net.path_arcs(r))
            nds |= set(r)
        allowed.append(sorted(arcs))
        nodes_of.append(sorted(nds))
    col = 0
    xi, hi, yi = {}, {}, {}
    for li in range(L):
        for a in allowed[li]:
            for s in range(S):
                xi[(li, a, s)] = col; col += 1
        for n in nodes_of[li]:
            for s in range(S):
                hi[(li, n, s)] = col; col += 1
        for s in range(S):
            yi[(li, s)] = col; col += 1
    nv = col
    R, C, V, beq = [], [], [], []
    r = 0
    for li, l in enumerate(lots):
        rel = release_steps(l, dt, S)
        for n in nodes_of[li]:
            ins = [(a, net.arcs[a][2]) for a in allowed[li] if net.arcs[a][1] == n]
            outs = [a for a in allowed[li] if net.arcs[a][0] == n]
            for s in range(S):
                for a, tau in ins:
                    if s - tau >= 0:
                        R.append(r); C.append(xi[(li, a, s - tau)]); V.append(1.0)
                for a in outs:
                    R.append(r); C.append(xi[(li, a, s)]); V.append(-1.0)
                if s > 0:
                    R.append(r); C.append(hi[(li, n, s - 1)]); V.append(1.0)
                R.append(r); C.append(hi[(li, n, s)]); V.append(-1.0)
                if n == l.dest:
                    R.append(r); C.append(yi[(li, s)]); V.append(-1.0)
                beq.append(-(rel[s] if n == l.origin else 0.0))
                r += 1
    Aeq = sparse.csr_matrix((V, (R, C)), shape=(r, nv))
    R, C, V, bub = [], [], [], []
    r = 0
    cap_rows = {}
    users = {}
    for li in range(L):
        for a in allowed[li]:
            users.setdefault(a, []).append(li)
    for a, lis in users.items():
        k = net.arcs[a][3]
        for s in range(S):
            for li in lis:
                R.append(r); C.append(xi[(li, a, s)]); V.append(1.0)
            bub.append(net.cap(k, int(s * dt) + 1) * dt)
            cap_rows[(a, s)] = r
            r += 1
    for node, u in net.unload.items():
        lis = [li for li, l in enumerate(lots) if l.dest == node]
        if not lis:
            continue
        for s in range(S):
            for li in lis:
                R.append(r); C.append(yi[(li, s)]); V.append(1.0)
            bub.append(u * dt)
            r += 1
    Aub = sparse.csr_matrix((V, (R, C)), shape=(r, nv))
    c = np.zeros(nv)
    for li, l in enumerate(lots):
        for s in range(S):
            c[yi[(li, s)]] = -l.weight * (S - s) * dt        # минус «сколько шагов эшелон уже на месте»
        for a in allowed[li]:
            for s in range(S):
                c[xi[(li, a, s)]] += 1e-4 * net.arcs[a][2]
    res = linprog(c, A_ub=Aub, b_ub=np.array(bub), A_eq=Aeq, b_eq=np.array(beq), bounds=(0, None), method="highs")
    if res.status != 0:
        raise RuntimeError(res.message)
    x = res.x
    out = dict(arrivals={}, load={}, dual={}, nvars=nv, flow={})
    for (li, a, s_), ci in xi.items():
        v = x[ci]
        if v > 1e-6:
            key = (li, a, int(s_ * dt))
            out["flow"][key] = out["flow"].get(key, 0.0) + v
    for li, l in enumerate(lots):
        out["arrivals"][l.name] = to_days([x[yi[(li, s)]] for s in range(S)], dt, T)
    for (a, s), rr in cap_rows.items():
        d = int(s * dt)
        key = (a, d)
        out["load"][key] = out["load"].get(key, 0.0) + sum(x[xi[(li, a, s)]] for li in users[a])
        out["dual"][key] = out["dual"].get(key, 0.0) - res.ineqlin.marginals[rr]
    out["objective"] = float(res.fun)
    return out


# ====================================================================== симуляция
def simulate(net: Network, lots: list, T: int = 80, rule="fifo", delay=None, seed=0, routes=None):
    """Фиксированный маршрут (routes[lot.name], lot.route или кратчайший); на каждом участке в шаг уходит не больше
    cap·dt поездов (дробная ёмкость копится, но не больше одного шага простоя); в узле назначения — очередь
    выгрузки с ёмкостью net.unload (как в LP). Прибытие = выгрузка. Очередь — fifo или priority.
    delay(lot, rng) → доп. сутки готовности эшелона."""
    rng = np.random.default_rng(seed)
    dt = net.dt
    S = int(round(T / dt))
    trains = []
    for li, l in enumerate(lots):
        route = (routes or {}).get(l.name) or l.route or net.routes(l.origin, l.dest, 1, l.forbid_roads)[0]
        arcs = net.path_arcs(route)
        rel = release_steps(l, dt, S)
        for s0, n in enumerate(rel):
            for _ in range(int(n)):
                extra = delay(l, rng) if delay else 0.0
                s = s0 + int(round(extra / dt))
                trains.append(dict(lot=li, arcs=arcs, pos=0, enq=s, arrive=None, dest=l.dest, ready=s, route=route, log=[]))
    key = (lambda tr: (lots[tr["lot"]].priority, tr["enq"])) if rule == "priority" else (lambda tr: tr["enq"])
    queues = {}
    unload_q = {}
    for tr in trains:
        queues.setdefault(tr["arcs"][0], []).append(tr)
    bucket, ubucket = {}, {}
    transit = []
    for s in range(S):
        day = int(s * dt) + 1
        nxt = []
        for (ts, tr) in transit:
            if ts <= s:
                if tr["pos"] >= len(tr["arcs"]):
                    tr["enq"] = ts
                    unload_q.setdefault(tr["dest"], []).append(tr)
                else:
                    tr["enq"] = ts
                    queues.setdefault(tr["arcs"][tr["pos"]], []).append(tr)
            else:
                nxt.append((ts, tr))
        transit = nxt
        for a, q in queues.items():
            u, v, tau, k = net.arcs[a]
            c = net.cap(k, day) * dt
            ready = [tr for tr in q if tr["enq"] <= s]
            bucket[a] = bucket.get(a, 0.0) + c
            n = min(int(bucket[a] + 1e-9), len(ready))
            if n:
                ready.sort(key=key)
                for tr in ready[:n]:
                    q.remove(tr)
                    tr["pos"] += 1
                    tr["log"].append((s, s + tau))          # (шаг отправления, шаг прибытия) по участку
                    transit.append((s + tau, tr))
                bucket[a] -= n
            bucket[a] = min(bucket[a], max(1.0, c))     # простой не копит больше одного шага ёмкости
        for node, q in unload_q.items():
            ready = [tr for tr in q if tr["enq"] <= s]
            if node in net.unload:
                c = net.unload[node] * dt
                ubucket[node] = ubucket.get(node, 0.0) + c
                n = min(int(ubucket[node] + 1e-9), len(ready))
                ubucket[node] = min(ubucket[node] - n, max(1.0, c))
            else:
                n = len(ready)
            ready.sort(key=key)
            for tr in ready[:n]:
                q.remove(tr)
                tr["arrive"] = s
    arr = {l.name: np.zeros(S) for l in lots}
    unfinished = 0
    for tr in trains:
        if tr["arrive"] is not None and tr["arrive"] < S:
            arr[lots[tr["lot"]].name][tr["arrive"]] += 1
        else:
            unfinished += 1
    return dict(arrivals={k: to_days(v, dt, T) for k, v in arr.items()}, unfinished=unfinished, trains=trains)


def window(profile, q=(0.05, 0.95), total=None):
    """Дни, к концу которых прибыло q[0] и q[1] доли ПОЛНОГО спроса (total; по умолчанию — прибывших).
    Если доля не достигнута к концу горизонта — None."""
    cum = np.cumsum(profile)
    tot = total if total is not None else cum[-1]
    if tot <= 0:
        return (None, None)
    def at(f):
        i = int(np.searchsorted(cum, f * tot - 1e-6))
        return i + 1 if i < len(cum) else None
    return (at(max(q[0], 1e-6 / tot)), at(q[1]))
