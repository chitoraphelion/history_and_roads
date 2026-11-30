"""Проверки решателей: FW против независимой минимизации, LP-двойственные, max-flow = min-cut, Пигу."""
import numpy as np
from scipy.optimize import minimize, linprog

import core


def tiny_net():
    """Сеть Браесса-типа: 4 узла, 5 дуг (обе стороны не нужны — используем ориентированный набор)."""
    class N:  # минимальный «Net» для aon/frank_wolfe
        pass
    n = N()
    n.ids = ["s", "a", "b", "t"]
    n.idx = {k: i for i, k in enumerate(n.ids)}
    n.arcs = [(0, 1, 0), (0, 2, 1), (1, 3, 2), (2, 3, 3), (1, 2, 4)]
    n.t0 = np.array([1.0, 2.0, 2.0, 1.0, 0.2])
    n.cap = np.array([1.0, 3.0, 3.0, 1.0, 1.0])
    n.km = n.t0 * 100
    n.n = 4
    n.csr = lambda w: core.sparse.csr_matrix((w, ([a for a, _, _ in n.arcs], [b for _, b, _ in n.arcs])), shape=(4, 4))
    return n


def test_fw_vs_direct():
    net = tiny_net()
    odk = {"grain": {(0, 3): 2.0}}
    paths = [[0, 2], [1, 3], [0, 4, 3]]
    A = np.zeros((5, 3))
    for j, p in enumerate(paths):
        A[p, j] = 1
    for mode in ("UE", "SO"):
        r = core.frank_wolfe(net, odk, mode, max_iter=20000, tol=1e-9)

        def obj(x):
            y = A @ x
            t0, c = net.t0, net.cap
            if mode == "UE":
                return float((t0 * (y + 0.15 * c / 5 * (y / c) ** 5)).sum())
            return float((y * core.bpr(t0, c, y)).sum())
        res = minimize(obj, np.ones(3) * 2 / 3, method="SLSQP", bounds=[(0, None)] * 3,
                       constraints=[{"type": "eq", "fun": lambda x: x.sum() - 2.0}], options=dict(ftol=1e-14, maxiter=1000))
        y_direct = A @ res.x
        err = np.abs(r["y"] - y_direct).max()
        print(f"{mode}: FW y={np.round(r['y'], 4)}  direct y={np.round(y_direct, 4)}  max|Δ|={err:.2e}  gap={r['gaps'][-1]:.1e}")
        assert err < 2e-3


def test_lp_duals_and_maxflow():
    net = tiny_net()
    net.cap = np.array([1.0, 1.0, 1.0, 1.0, 1.0])
    odk = {"grain": {(0, 3): 1.8}}
    r = core.stationary_lp(net, odk)
    # доставка 1.8 ≤ min-cut 2; дешёвый путь s-a-t (2.0) насыщен, остальное по s-b-t (3.0) → λ на s-a или a-t ≥ 0
    print("LP y:", np.round(r["y"], 3), "λ:", np.round(r["lam"], 3), "unmet:", r["U"])
    assert r["U"] < 1e-5 and (r["lam"] >= -1e-9).all()
    # Уордроп со «стационарной динамикой»: τ = t0 + λ; используемые пути равны по τ
    tau = net.t0 + r["lam"]
    print("τ(s-a-t)=", tau[0] + tau[2], " τ(s-b-t)=", tau[1] + tau[3], " τ(s-a-b-t)=", tau[0] + tau[4] + tau[3])
    assert abs((tau[0] + tau[2]) - (tau[1] + tau[3])) < 1e-6
    # перегрузка: спрос 2.5 > разрез 2 → недопоставка 0.5
    r2 = core.stationary_lp(net, {"grain": {(0, 3): 2.5}})
    print("перегрузка: unmet =", round(r2["U"], 6))
    assert abs(r2["U"] - 0.5) < 1e-5
    mf = core.maxflow(net, ["s"], ["t"])
    print("max-flow s→t =", mf["value"], "cut:", mf["cut"])
    assert abs(mf["value"] - 2.0) < 1e-9 and abs(sum(c for _, _, c in mf["cut"]) - 2.0) < 1e-9


def test_pigou():
    # Пигу: x1 + x2 = 1, t1 = 1, t2 = x2. UE: x2=1, C=1; SO: x2=1/2, C=3/4 → PoA = 4/3
    ue_x2 = 1.0
    so = minimize(lambda x: (1 - x[0]) + x[0] ** 2, [0.3], bounds=[(0, 1)])
    poa = 1.0 / float(so.fun)
    print("Пигу: PoA =", round(poa, 6))
    assert abs(poa - 4 / 3) < 1e-6


if __name__ == "__main__":
    test_fw_vs_direct()
    test_lp_duals_and_maxflow()
    test_pigou()
    print("OK")
