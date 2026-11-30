"""Расчёт перевозки демобилизуемых: поезда по маршрутам, развёрнутые по дням.

Единица спроса — человек; единица перевозки — поезд, в котором едет q человек.
Направление перевозки k = (станция отправления фронта, губерния назначения). Для каждого направления заданы:
  N_k — сколько людей нужно перевезти, R_k(t) — сколько из них к дню t уже уволено и пришло на станцию отправления.
Маршрут r — путь по сети; поезд, отправленный в день t, занимает линию a в день t + (время хода до неё).

Ограничения:
  * людей сажают только из уже уволенных: q·Σ_{t'≤t} y[k,r,t'] ≤ R_k(t);
  * пропускная способность линии a в день d (поездов в одну сторону);
  * необязательно — общее число отправлений в сутки по стране (план 1917 г.: 80 поездов);
  * необязательно — оборот составов: поезд занят на время хода туда, обратно и стоянок; одновременно в обороте
    не больше P составов.
Цель — как можно раньше доставить всех: минимум суммы дней прибытия всех людей (что равно минимуму суммарного
ожидания и пути, раз дни увольнения заданы). Недоставленные к концу горизонта учитываются с большим штрафом и
показываются отдельно.

Это наилучший возможный график («идеальный диспетчер»), а не то, как было на деле. Ожидание здесь происходит на
станции отправления; в действительности часть его приходилась на узловые станции по пути.
"""
from dataclasses import dataclass, field
from itertools import islice
from math import ceil

import networkx as nx
import numpy as np
from scipy import sparse
from scipy.optimize import linprog


@dataclass
class Flow:
    key: str              # «источник→назначение»
    src: str
    dst: str
    people: float
    release: np.ndarray   # накопленное число уволенных к концу дня t (длина T)
    group: str = ""       # для итогов: например «КВО, за Волгой»
    access: int = 0       # сутки от станции отправления до первой станции сети (подход), прибавляются к пути


@dataclass
class Net:
    edges: list                     # (u, v, км, поездов в сутки по 1914 г., происхождение числа)
    speed: float = 200.0            # км в сутки
    factor: float = 0.5             # доля пропускной способности 1914 г., доступная для демобилизуемых
    overrides: dict = field(default_factory=dict)   # (u, v) → множитель (в обе стороны)
    closures: dict = field(default_factory=dict)    # (u, v) → день, с которого линия закрыта

    def __post_init__(self):
        self.G = nx.Graph()
        for (u, v, km, tr, org) in self.edges:
            self.G.add_edge(u, v, km=km, trains=tr, origin=org)

    def cap(self, u, v, day):
        d = self.G[u][v]
        c = d["trains"] * self.factor * self.overrides.get((u, v), self.overrides.get((v, u), 1.0))
        cl = self.closures.get((u, v), self.closures.get((v, u)))
        return 0.0 if (cl is not None and day >= cl) else c

    def routes(self, s, t, k=2, ratio=1.25):
        try:
            paths = list(islice(nx.shortest_simple_paths(self.G, s, t, weight="km"), k))
        except nx.NetworkXNoPath:
            return []
        km = lambda p: sum(self.G[p[i]][p[i + 1]]["km"] for i in range(len(p) - 1))
        best = km(paths[0])
        return [p for p in paths if km(p) <= ratio * best]

    def path_km(self, p):
        return sum(self.G[p[i]][p[i + 1]]["km"] for i in range(len(p) - 1))


def solve(net: Net, flows: list, T: int, q: float, budget=None, pool=None, turnaround=3.0, k_routes=2,
          penalty=None, dt=2, verbose=False):
    """Наилучший график. Время — шагами по dt суток. Для каждого направления k ведётся очередь на станции
    отправления: w[k,s] = w[k,s-1] + уволено за шаг s − q·(отправлено поездов за шаг s). Цель — минимум
    человеко-суток ожидания плюс человеко-суток в пути; люди, не уехавшие к концу горизонта, — с большим штрафом.
    budget — отправлений в сутки по стране; pool — составов в обороте (поезд занят 2·путь + стоянки).
    Возвращает прибытия по направлениям (по суткам), очереди, загрузку линий и двойственные оценки."""
    S = ceil(T / dt)
    departure_days = np.minimum(T - 1, (np.arange(S) + 1) * dt - 1)
    penalty = penalty if penalty is not None else 2.0 * T
    cols = []                          # поезда: (k, r, шаг, смещения по дугам в шагах, путь в сутках)
    routes = {}
    for ki, f in enumerate(flows):
        rs = net.routes(f.src, f.dst, k_routes)
        routes[f.key] = rs
        rel_steps = f.release[departure_days]
        first = int(np.argmax(rel_steps > 1e-9)) if rel_steps[-1] > 0 else S
        for ri, p in enumerate(rs):
            travel, offsets = float(f.access), []
            for i in range(len(p) - 1):
                offsets.append(((p[i], p[i + 1]), travel))
                travel += net.G[p[i]][p[i + 1]]["km"] / net.speed
            offsets = tuple(offsets)
            for s in range(first, S):
                cols.append((ki, ri, s, offsets, travel))
    ny = len(cols)
    K = len(flows)
    # переменные: y (поезда), w[k,s] (очередь в конце шага), u[k] (не уехали к концу)
    w0 = ny
    nv = ny + K * S
    c = np.zeros(nv)
    for j, (ki, ri, s, offs, tt) in enumerate(cols):
        c[j] = q * tt                                  # человеко-сутки в пути
    c[w0:] = dt                                        # человеко-сутки ожидания: очередь × длина шага
    for ki in range(K):
        c[w0 + ki * S + S - 1] += penalty              # кто не уехал к концу — штраф
    # равенства очереди
    Re, Ce, Ve, be = [], [], [], []
    for ki, f in enumerate(flows):
        rel_steps = f.release[departure_days]
        inc = np.diff(np.r_[0.0, rel_steps])
        for s in range(S):
            r = ki * S + s
            Re.append(r); Ce.append(w0 + r); Ve.append(1.0)
            if s > 0:
                Re.append(r); Ce.append(w0 + r - 1); Ve.append(-1.0)
            be.append(inc[s])
    for j, (ki, ri, s, offs, tt) in enumerate(cols):
        Re.append(ki * S + s); Ce.append(j); Ve.append(q)
    A_eq = sparse.csr_matrix((Ve, (Re, Ce)), shape=(K * S, nv))
    # неравенства: линии по шагам
    R, C, V, b = [], [], [], []
    row = 0
    use = {}
    for j, (ki, ri, s, offs, tt) in enumerate(cols):
        for (arc, off) in offs:
            st = int((departure_days[s] + off) // dt)
            use.setdefault((arc, st), []).append(j)
    arc_rows = {}
    for (arc, st), js in use.items():
        day = st * dt
        for j in js:
            R.append(row); C.append(j); V.append(1.0)
        b.append(net.cap(arc[0], arc[1], day) * dt)
        arc_rows[(arc, st)] = row
        row += 1
    if budget is not None:
        by_s = {}
        for j, (ki, ri, s, offs, tt) in enumerate(cols):
            by_s.setdefault(s, []).append(j)
        for s, js in by_s.items():
            for j in js:
                R.append(row); C.append(j); V.append(1.0)
            b.append(budget * dt)
            row += 1
    if pool is not None:
        occ = {}
        for j, (ki, ri, s, offs, tt) in enumerate(cols):
            cyc = int(np.ceil((2 * tt + turnaround) / dt))
            for st in range(s, min(s + cyc, S + 40)):
                occ.setdefault(st, []).append(j)
        for st, js in occ.items():
            for j in js:
                R.append(row); C.append(j); V.append(1.0)
            b.append(pool)
            row += 1
    A_ub = sparse.csr_matrix((V, (R, C)), shape=(row, nv)) if row else None
    res = linprog(c, A_ub=A_ub, b_ub=np.array(b) if row else None, A_eq=A_eq, b_eq=np.array(be),
                  bounds=(0, None), method="highs", options=dict(disp=verbose))
    if res.status != 0:
        raise RuntimeError(res.message)
    x = res.x
    H = T + ceil(max((col[-1] for col in cols), default=0))
    arrivals = {f.key: np.zeros(H) for f in flows}
    boarded = {f.key: np.zeros(S) for f in flows}
    load = {}
    for j, (ki, ri, s, offs, tt) in enumerate(cols):
        v = x[j]
        if v <= 1e-9:
            continue
        f = flows[ki]
        boarded[f.key][s] += q * v
        a = int(departure_days[s]) + ceil(tt)
        arrivals[f.key][a] += q * v
        for (arc, off) in offs:
            st = int((departure_days[s] + off) // dt)
            load[(arc, st)] = load.get((arc, st), 0.0) + v / dt
    queue = {f.key: x[w0 + ki * S: w0 + (ki + 1) * S] for ki, f in enumerate(flows)}
    dual = {}
    if row and res.ineqlin is not None:
        for key, rr in arc_rows.items():
            m = -res.ineqlin.marginals[rr]
            if m > 1e-9:
                dual[key] = m
    undelivered = {f.key: float(queue[f.key][-1]) for f in flows}
    return dict(arrivals=arrivals, boarded=boarded, queue=queue, load=load, dual=dual, undelivered=undelivered,
                routes=routes, objective=float(res.fun), nvars=nv, nrows=row + K * S, dt=dt, S=S)


def free_arrivals(net: Net, flows: list, T: int, dt=1):
    """Шаг А: никаких ограничений — человек уезжает в день увольнения кратчайшим путём."""
    days = np.minimum(T - 1, (np.arange(ceil(T / dt)) + 1) * dt - 1)
    travel = {f.key: ceil(f.access + net.path_km(net.routes(f.src, f.dst, 1)[0]) / net.speed) for f in flows}
    H = T + max(travel.values(), default=0)
    out = {}
    for f in flows:
        arr = np.zeros(H)
        arr[days + travel[f.key]] = np.diff(f.release[days], prepend=0)
        out[f.key] = arr
    return out


def simulate_fifo(net: Net, flows: list, T: int, q: float, budget=None, extra_people=1.0):
    """Без общего графика: поезд формируется на станции отправления, когда набралось q·extra_people человек одного
    направления, идёт кратчайшим путём; на каждой линии поезда пропускаются в порядке подхода к ней, лишние ждут
    на станции перед линией. budget — сколько поездов в сутки может отправить вся страна (в порядке очереди).
    extra_people > 1 — переполненные поезда (люди на крышах, в товарных вагонах). Возвращает прибытия по
    направлениям и наибольшие очереди поездов на узлах."""
    H = T + 80
    qq = q * extra_people
    route = {f.key: [net.G[p[i]][p[i + 1]] and (p[i], p[i + 1]) for i in range(len(p) - 1)]
             for f in flows for p in net.routes(f.src, f.dst, 1)[:1]}
    tau = {f.key: [net.G[u][v]["km"] / net.speed for (u, v) in route[f.key]] for f in flows}
    waiting = {f.key: 0.0 for f in flows}           # людей на станции отправления
    first_wait = {f.key: [] for f in flows}         # дни увольнения тех, кто ждёт (для очереди отправлений)
    trains = []                                     # поезд: dict(key, pos, ready, born)
    queues = {}                                     # дуга → список поездов, ожидающих её
    arrivals = {f.key: np.zeros(H) for f in flows}
    max_queue = {}
    rel_prev = {f.key: 0.0 for f in flows}
    access = {f.key: f.access for f in flows}
    for d in range(H):
        # выпуск
        counts = []
        for f in flows:
            r = f.release[min(d, T - 1)]
            waiting[f.key] += r - rel_prev[f.key]
            rel_prev[f.key] = r
            counts.append((f.key, int(waiting[f.key] // qq)))
        cand = []                                    # по очереди от всех направлений, чтобы никто не шёл первым
        for i in range(max([n for _, n in counts] + [0])):
            cand += [(d, key) for key, n in counts if n > i]
        if budget is not None:
            cand = cand[:int(budget)] if np.isscalar(budget) else cand[:int(budget[min(d, T - 1)])]
        for (_, key) in cand:
            waiting[key] -= qq
            acc = access[key]
            tr = dict(key=key, pos=0, ready=d + acc)
            if route[key]:
                queues.setdefault(route[key][0], []).append(tr)
        # движение: каждая дуга пропускает cap поездов в сутки из готовых
        moved = []
        for arc, qlist in queues.items():
            ready = [t for t in qlist if t["ready"] <= d]
            n = int(net.cap(arc[0], arc[1], min(d, T - 1)) + 1e-9)
            for t in ready[:n]:
                qlist.remove(t)
                moved.append((arc, t))
            if len(qlist):
                max_queue[arc[0]] = max(max_queue.get(arc[0], 0), len([t for t in qlist if t["ready"] <= d]))
        for arc, t in moved:
            k = t["key"]
            t["ready"] = d + tau[k][t["pos"]]
            t["pos"] += 1
            if t["pos"] >= len(route[k]):
                a = int(np.ceil(t["ready"]))
                if a < H:
                    arrivals[k][a] += qq
            else:
                queues.setdefault(route[k][t["pos"]], []).append(t)
    return dict(arrivals=arrivals, max_queue=max_queue, left_at_source=waiting)
