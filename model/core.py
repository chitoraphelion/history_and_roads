"""Ядро: граф года, гравитационная модель, UE/SO (Франк–Вулф), LP стационарной динамики, max-flow."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import networkx as nx
import numpy as np
from scipy import sparse
from scipy.optimize import linprog
from scipy.sparse.csgraph import dijkstra

import network_data as ND
import scenarios as SC

MT_PER_YEAR_TO_WAGONS_DAY = 1e6 / 16.4 / 365.0  # 1 Мт/год ≈ 167 гружёных вагонов/сутки
BPR_ALPHA, BPR_BETA = 0.15, 4.0
COMMODITIES = ["grain", "coal", "mil"]
RAIL_NODES = ND.NODES | SC.TRANSIT_NODES


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ============================================================ граф года
@dataclass
class Net:
    year: int
    ids: list
    idx: dict
    owner: list
    arcs: list            # (u, v, edge_index)
    t0: np.ndarray        # сутки
    cap: np.ndarray       # гружёных вагонов/сутки на направление (уже с κ)
    km: np.ndarray
    edges: list           # неориентированные рёбра: dict
    kappa: float = 1.0
    unify: bool = False   # контрфакт: все режимы — одна зона, стыки открыты

    @property
    def n(self):
        return len(self.ids)

    def csr(self, w):
        u = [a[0] for a in self.arcs]
        v = [a[1] for a in self.arcs]
        return sparse.csr_matrix((w, (u, v)), shape=(self.n, self.n))


def regime_of(year, nid):
    return SC.CONTROL[year].get(nid, SC.DEFAULT_REGIME[year])


def link_factor(year, r1, r2):
    if r1 == r2:
        return 1.0
    links = SC.LINKS[year]
    return links.get((r1, r2), links.get((r2, r1), 0.0))


def build_net(year: int, kappa: float = 1.0, unify: bool = False, *, extra_corridors=(), blocked=()) -> Net:
    cfg = SC.YEARS[year]
    ids = list(RAIL_NODES)
    idx = {k: i for i, k in enumerate(ids)}
    owner = [regime_of(year, k) for k in ids]
    edges, arcs, t0, cap, km = [], [], [], [], []
    overrides = SC.EDGE_OVERRIDES.get(year, {})
    base = [edge for edge in ND.EDGES if frozenset(edge[:2]) not in SC.REPLACED_CORRIDORS]
    closed = {frozenset(pair) for pair in blocked}
    for (a, b, cls, built) in (*base, *SC.ADDED_CORRIDORS, *extra_corridors):
        if built is not None and built > year:
            continue
        if year > 1916 and ((a, b) in SC.REGAUGED_AFTER_1916 or (b, a) in SC.REGAUGED_AFTER_1916):
            cls = "C"
        if year > 1916 and ((a, b) in SC.DOUBLED_AFTER_1916 or (b, a) in SC.DOUBLED_AFTER_1916):
            cls = "A"
        la, lb = RAIL_NODES[a], RAIL_NODES[b]
        L = haversine_km(la[1], la[2], lb[1], lb[2]) * ND.DETOUR
        tt = L / ND.COMMERCIAL_SPEED_KM_DAY[cls]
        physical = ND.CLASS_PAIRS[cls] * ND.WAGONS_PER_TRAIN * ND.FREIGHT_SHARE
        f_link = 1.0 if unify else link_factor(year, owner[idx[a]], owner[idx[b]])
        pair = frozenset((a, b))
        f_over, note = overrides.get((a, b), overrides.get((b, a), (1.0, SC.CORRIDOR_NOTES.get(pair, ""))))
        if pair in closed:
            f_over, note = 0.0, "Участок закрыт в этом сравнении"
        c = physical * cfg["cap_factor"] * f_link * f_over * kappa
        e = dict(id=len(edges), u=a, v=b, cls=cls, km=L, t0=tt, cap=c, physical=physical,
                 f_link=f_link, note=note, closed=c <= 1e-9)
        edges.append(e)
        if c > 1e-9:
            for (x, y) in ((a, b), (b, a)):
                arcs.append((idx[x], idx[y], e["id"]))
                t0.append(tt)
                cap.append(c)
                km.append(L)
    return Net(year, ids, idx, owner, arcs, np.array(t0), np.array(cap), np.array(km), edges, kappa, unify)


# ============================================================ спрос
def node_pop(year, nid):
    base = RAIL_NODES[nid][3]
    if year == 1921 and nid in SC.POP_1921:
        return SC.POP_1921[nid]
    if year == 1919 and nid in SC.POP_1919:
        return SC.POP_1919[nid]
    return base * SC.URBAN_SHRINK[year]


def supply_demand(year):
    """Возвращает {commodity: (Q dict, R dict)} в Мт/год (военные — в вагонах/сутки, отдельно)."""
    cfg = SC.YEARS[year]
    # зерно
    Qg = {}
    for k, v in SC.GRAIN_SRC.items():
        f = cfg["prod_factor"] * SC.GRAIN_SRC_FACTOR.get(year, {}).get(k, 1.0)
        if v * f > 0:
            Qg[k] = v * f
    Rg = {}
    for k in ND.NODES:
        r = node_pop(year, k) * SC.GRAIN_PER_CAPITA_URBAN / 1000.0
        r += SC.GRAIN_EXTRA_DEM.get(k, 0.0)
        if year == 1914:
            r += SC.GRAIN_EXPORT_1914.get(k, 0.0)
        if year == 1921:
            r += SC.FAMINE_NEED_1921.get(k, 0.0)
        Rg[k] = r
    # уголь
    cf = SC.COAL_FACTOR[year]
    Qc = {k: v * cf for k, v in SC.COAL_SRC.items()}
    if year == 1914:
        for k, v in SC.COAL_IMPORT_1914.items():
            Qc[k] = Qc.get(k, 0) + v
    Rc = {k: v * cf for k, v in SC.COAL_DEM.items()}
    return {"grain": _net_local(Qg, Rg), "coal": _net_local(Qc, Rc)}


def _net_local(Q, R):
    """Местное предложение сначала покрывает местный спрос (неттинг в узле)."""
    keys = set(Q) | set(R)
    q, r = {}, {}
    for k in keys:
        d = Q.get(k, 0.0) - R.get(k, 0.0)
        if d > 1e-12:
            q[k] = d
        elif d < -1e-12:
            r[k] = -d
    return q, r, {k: min(Q.get(k, 0), R.get(k, 0)) for k in keys if min(Q.get(k, 0), R.get(k, 0)) > 0}


def zones(net: Net):
    """Группы (торговая зона × связная компонента открытой сети). Возвращает массив меток узлов."""
    year = net.year
    # зоны: объединяем режимы, между которыми связь > 0
    regs = sorted(set(net.owner))
    parent = {r: r for r in regs}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for (r1, r2), f in SC.LINKS[year].items():
        if f > 0 and r1 in parent and r2 in parent:
            parent[find(r1)] = find(r2)
    if net.unify:
        for r in regs:
            parent[find(r)] = find(regs[0])
    g = nx.Graph()
    g.add_nodes_from(range(net.n))
    g.add_edges_from((a, b) for a, b, _ in net.arcs)
    comp = {}
    for ci, cc in enumerate(nx.connected_components(g)):
        for v in cc:
            comp[v] = ci
    return [f"{find(net.owner[i])}|{comp[i]}" for i in range(net.n)]


def shortest(net: Net, weights=None):
    w = net.t0 if weights is None else weights
    D, P = dijkstra(net.csr(w), directed=True, return_predecessors=True)
    return D, P


def path_km_matrix(net: Net, D, P):
    """Длина (км) вдоль дерева кратчайших (по времени) путей."""
    kmw = {(a, b): L for (a, b, _), L in zip(net.arcs, net.km)}
    K = np.full(D.shape, np.inf)
    for s in range(D.shape[0]):
        K[s, s] = 0.0
        for v in np.argsort(D[s]):
            p = P[s, v]
            if p >= 0 and np.isfinite(D[s, v]):
                K[s, v] = K[s, p] + kmw[(p, v)]
    return K


def furness(Q, R, F, iters=5000, tol=1e-10):
    """Двусторонняя балансировка ρ = a_s b_d Q_s R_d F_sd. Требует ΣQ = ΣR и F > 0 (группа связна)."""
    assert np.all(np.isfinite(F)) and (F.sum(1) > 0).all() and (F.sum(0) > 0).all(), "нет допустимой поддержки"
    F = F / F.max()
    a = np.ones(len(Q))
    b = np.ones(len(R))
    for _ in range(iters):
        a = 1.0 / np.maximum((F * (b * R)[None, :]).sum(1), 1e-300)
        b = 1.0 / np.maximum((F.T * (a * Q)[None, :]).sum(1), 1e-300)
        rho = (a * Q)[:, None] * (b * R)[None, :] * F
        if np.abs(rho.sum(1) - Q).max() < tol * max(1.0, Q.max()):
            break
    assert np.abs(rho.sum(1) - Q).max() < 1e-6 * max(1.0, Q.max()) and np.abs(rho.sum(0) - R).max() < 1e-6 * max(1.0, R.max())
    return rho


def gravity(net: Net, Q: dict, R: dict, gamma: float, D):
    """Гравитационная модель по группам. Возвращает (OD dict (s,d)->Мт/год, отчёт)."""
    lab = zones(net)
    groups = {}
    for k in set(Q) | set(R):
        groups.setdefault(lab[net.idx[k]], set()).add(k)
    od = {}
    rep = dict(need=sum(R.values()), supply=sum(Q.values()), rationed_short=0.0, unsold=0.0, by_sink={}, groups={})
    for g, members in groups.items():
        S = [k for k in members if Q.get(k, 0) > 0]
        T = [k for k in members if R.get(k, 0) > 0]
        qs = np.array([Q[k] for k in S])
        rs = np.array([R[k] for k in T])
        if len(S) == 0 or len(T) == 0:
            rep["groups"][g] = dict(Q=float(qs.sum()) if len(S) else 0.0, R=float(rs.sum()) if len(T) else 0.0,
                                    regimes=sorted({net.owner[net.idx[k]] for k in members}))
            rep["rationed_short"] += rs.sum() if len(T) else 0.0
            rep["unsold"] += qs.sum() if len(S) else 0.0
            for k in T:
                rep["by_sink"][k] = dict(need=R[k], alloc=0.0)
            continue
        tq, tr = qs.sum(), rs.sum()
        rep["groups"][g] = dict(Q=float(tq), R=float(tr), regimes=sorted({net.owner[net.idx[k]] for k in members}))
        if tq < tr:
            rs2, qs2 = rs * tq / tr, qs
            rep["rationed_short"] += tr - tq
        else:
            qs2, rs2 = qs * tr / tq, rs
            rep["unsold"] += tq - tr
        si = [net.idx[k] for k in S]
        ti = [net.idx[k] for k in T]
        C = D[np.ix_(si, ti)]
        F = np.exp(-gamma * np.where(np.isfinite(C), C, 1e9))
        rho = furness(qs2, rs2, F)
        for i, s in enumerate(S):
            for j, d in enumerate(T):
                if rho[i, j] > 1e-9:
                    od[(s, d)] = rho[i, j]
        for j, d in enumerate(T):
            rep["by_sink"][d] = dict(need=R[d], alloc=float(rs2[j]))
    return od, rep


def mean_km(od, net, K):
    tot = sum(od.values())
    return sum(v * K[net.idx[s], net.idx[d]] for (s, d), v in od.items()) / max(tot, 1e-12)


def calibrate_gamma(net, Q, R, target_km, D, K):
    lo, hi = 1e-4, 5.0
    for _ in range(60):
        mid = math.sqrt(lo * hi)
        od, _ = gravity(net, Q, R, mid, D)
        m = mean_km(od, net, K)
        if m > target_km:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


# ============================================================ назначение UE / SO (Франк–Вулф)
def bpr(t0, cap, y):
    return t0 * (1 + BPR_ALPHA * (y / cap) ** BPR_BETA)


def bpr_d(t0, cap, y):
    return t0 * BPR_ALPHA * BPR_BETA * (y / cap) ** (BPR_BETA - 1) / cap


def assignment_inputs(net: Net, odk):
    origins = sorted({s for od in odk.values() for s, _ in od})
    origin_index = {s: i for i, s in enumerate(origins)}
    demand = np.zeros((len(origins), net.n, len(COMMODITIES)))
    for k, commodity in enumerate(COMMODITIES):
        for (s, d), flow in odk.get(commodity, {}).items():
            demand[origin_index[s], d, k] += flow
    arc_index = np.full((net.n, net.n), -1, dtype=int)
    for i, (u, v, _) in enumerate(net.arcs):
        arc_index[u, v] = i
    return origins, demand, arc_index


def aon(net: Net, cost, odk, *, prepared=None):
    """All-or-nothing: по каждому кратчайшему пути отправляем весь заданный поток."""
    origins, demand, arc_index = assignment_inputs(net, odk) if prepared is None else prepared
    flows = np.zeros((len(net.arcs), len(COMMODITIES)))
    if not origins:
        return flows.T
    distances, predecessors = dijkstra(net.csr(cost), directed=True, indices=origins,
                                       return_predecessors=True)
    remaining = demand.copy()
    rows = np.arange(len(origins))
    # Идём по деревьям кратчайших путей по убыванию расстояния от истока.
    # На каждом шаге обрабатываем по одному узлу из каждого дерева вместе.
    for nodes in np.argsort(-distances, axis=1).T:
        parents = predecessors[rows, nodes]
        loads = remaining[rows, nodes]
        active = (parents >= 0) & loads.any(axis=1)
        tree, node, parent, load = rows[active], nodes[active], parents[active], loads[active]
        np.add.at(flows, arc_index[parent, node], load)
        remaining[tree, parent] += load
    return flows.T


def frank_wolfe(net: Net, odk, mode="UE", max_iter=3000, tol=1e-4, log_every=1):
    t0, cap = net.t0, net.cap
    prepared = assignment_inputs(net, odk)
    X = aon(net, t0, odk, prepared=prepared)
    gaps = []
    for it in range(max_iter):
        y = X.sum(0)
        t = bpr(t0, cap, y)
        c = t if mode == "UE" else t + y * bpr_d(t0, cap, y)
        Xa = aon(net, c, odk, prepared=prepared)
        ya = Xa.sum(0)
        tc = float((y * c).sum())
        gap = (tc - float((ya * c).sum())) / max(tc, 1e-12)
        gaps.append(gap)
        if gap < tol:
            break
        d = ya - y
        lo, hi = 0.0, 1.0
        for _ in range(50):
            lam = 0.5 * (lo + hi)
            yy = y + lam * d
            tt = bpr(t0, cap, yy)
            g = tt if mode == "UE" else tt + yy * bpr_d(t0, cap, yy)
            if (d * g).sum() > 0:
                hi = lam
            else:
                lo = lam
        lam = 0.5 * (lo + hi)
        X = X + lam * (Xa - X)
    y = X.sum(0)
    t = bpr(t0, cap, y)
    return dict(X=X, y=y, t=t, TC=float((y * t).sum()), gaps=gaps, iters=len(gaps))


# ============================================================ LP стационарной динамики (Нестеров–де Пальма)
def stationary_lp(net: Net, odk):
    """Двухэтапная LP. Этап 1: максимум доставки при жёстких ёмкостях. Этап 2: минимум Σ t0·y при той же доставке.
    Переменные: y[k,s,a] ≥ 0, u[k,s,d] ∈ [0, ρ]."""
    m, n = len(net.arcs), net.n
    blocks = []  # (k, s, [(d, rho)])
    for ki, k in enumerate(COMMODITIES):
        bys = {}
        for (s, d), v in odk.get(k, {}).items():
            bys.setdefault(s, []).append((d, v))
        for s, lst in sorted(bys.items()):
            blocks.append((ki, s, lst))
    nb = len(blocks)
    ny = nb * m
    u_index = []
    for bi, (ki, s, lst) in enumerate(blocks):
        for d, v in lst:
            u_index.append((bi, d, v))
    nu = len(u_index)
    nvar = ny + nu
    # равенства: для блока b, узла v: Σout − Σin + [v==s]·Σu_sd − [v==d]·u_sd = [v==s]·Σρ − [v==d]·ρ
    rows, cols, vals = [], [], []
    beq = np.zeros(nb * n)
    tails = np.array([a for a, _, _ in net.arcs])
    heads = np.array([b for _, b, _ in net.arcs])
    for bi, (ki, s, lst) in enumerate(blocks):
        base = bi * m
        r0 = bi * n
        rows += list(r0 + tails); cols += list(base + np.arange(m)); vals += [1.0] * m
        rows += list(r0 + heads); cols += list(base + np.arange(m)); vals += [-1.0] * m
        for d, v in lst:
            beq[r0 + s] += v
            beq[r0 + d] -= v
    for ui, (bi, d, v) in enumerate(u_index):
        s = blocks[bi][1]
        rows += [bi * n + s, bi * n + d]; cols += [ny + ui, ny + ui]; vals += [1.0, -1.0]
    Aeq = sparse.csr_matrix((vals, (rows, cols)), shape=(nb * n, nvar))
    # ёмкости: Σ_b y[b,a] ≤ cap_a
    r, c = [], []
    for bi in range(nb):
        r += list(range(m)); c += list(bi * m + np.arange(m))
    Aub = sparse.csr_matrix((np.ones(len(r)), (r, c)), shape=(m, nvar))
    bub = net.cap.copy()
    bounds = [(0, None)] * ny + [(0, v) for (_, _, v) in u_index]
    # этап 1
    c1 = np.zeros(nvar); c1[ny:] = 1.0
    r1 = linprog(c1, A_ub=Aub, b_ub=bub, A_eq=Aeq, b_eq=beq, bounds=bounds, method="highs")
    assert r1.status == 0, r1.message
    U1 = float(r1.x[ny:].sum())
    deliv_value = -r1.ineqlin.marginals  # ценность ёмкости для доставки (ваг. доставлено на ваг. ёмкости)
    # этап 2
    c2 = np.zeros(nvar); c2[:ny] = np.tile(net.t0, nb)
    Aub2 = sparse.vstack([Aub, sparse.csr_matrix((np.ones(nu), (np.zeros(nu), ny + np.arange(nu))), shape=(1, nvar))])
    bub2 = np.concatenate([bub, [U1 + 1e-6 * max(1.0, U1) + 1e-6]])
    r2 = linprog(c2, A_ub=Aub2, b_ub=bub2, A_eq=Aeq, b_eq=beq, bounds=bounds, method="highs")
    assert r2.status == 0, r2.message
    lam = -r2.ineqlin.marginals[:m]  # добавочное равновесное время на насыщенных дугах, сут
    Y = r2.x[:ny].reshape(nb, m)
    X = np.zeros((len(COMMODITIES), m))
    for bi, (ki, s, lst) in enumerate(blocks):
        X[ki] += Y[bi]
    unmet = {}
    for ui, (bi, d, v) in enumerate(u_index):
        val = r2.x[ny + ui]
        if val > 1e-6:
            k = COMMODITIES[blocks[bi][0]]
            unmet[(k, net.ids[blocks[bi][1]], net.ids[d])] = float(val)
    y = X.sum(0)
    U2 = float(r2.x[ny:].sum())
    assert U2 <= U1 + 1e-5 * max(1.0, U1) + 1e-5
    return dict(X=X, y=y, lam=lam, deliv_value=deliv_value, unmet=unmet, U=U2, U1=U1,
                TC0=float((net.t0 * y).sum()), TCtau=float(((net.t0 + lam) * y).sum()))


# ============================================================ max-flow / min-cut
def maxflow(net: Net, sources, sinks, src_cap=None, snk_cap=None):
    sources = [s for s in sources if s not in set(sinks)]
    g = nx.DiGraph()
    for (a, b, _), c in zip(net.arcs, net.cap):
        if g.has_edge(a, b):
            g[a][b]["capacity"] += c
        else:
            g.add_edge(a, b, capacity=float(c))
    for s in sources:
        if s in net.idx:
            kw = {} if src_cap is None else dict(capacity=float(src_cap.get(s, 0)))
            g.add_edge("S", net.idx[s], **kw)
    for t in sinks:
        if t in net.idx:
            kw = {} if snk_cap is None else dict(capacity=float(snk_cap.get(t, 0)))
            g.add_edge(net.idx[t], "T", **kw)
    if "S" not in g or "T" not in g:
        return dict(value=0.0, cut=[])
    val, (Sset, Tset) = nx.minimum_cut(g, "S", "T")
    cut, term = [], []
    for a in Sset:
        for b in g.successors(a):
            if b not in Tset:
                continue
            if a == "S":
                term.append(("источник", net.ids[b], g[a][b].get("capacity", float("inf"))))
            elif b == "T":
                term.append(("сток", net.ids[a], g[a][b].get("capacity", float("inf"))))
            else:
                cut.append((net.ids[a], net.ids[b], g[a][b]["capacity"]))
    return dict(value=float(val), cut=cut, term=term, S=[net.ids[x] for x in Sset if x != "S"])
