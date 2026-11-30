"""Проверки движка: баланс, дробная ёмкость, выгрузка, недоставка, согласованность LP и симуляции."""
import numpy as np
from engine import Section, Road, Lot, Network, lp_concentration, simulate, window

R = {"r": Road("тест", 5, 5, 2)}


def net1(unload=None):
    # A—B—C; B—C 5 поездов/сут; 600 км при 300 км/сут → 1 сут хода
    return Network([Section("A", "B", 300, "r", 10), Section("B", "C", 300, "r", 5)], R, speed_km_day=300, dt=0.5,
                   unload=unload or {})


def test_fractional_capacity():
    # 100 эшелонов сразу: участок 5/сут должен пропускать в среднем 5/сут (а не 4)
    lots = [Lot("u", "u", "A", "C", 100, (1, 1))]
    sim = simulate(net1(), lots, T=40)
    arr = sim["arrivals"]["u"]
    busy = arr[arr > 0]
    assert abs(busy[1:-1].mean() - 5) < 0.2, busy
    print("дробная ёмкость: в среднем", busy[1:-1].mean(), "в сутки")


def test_unload_and_balance():
    lots = [Lot("u1", "u1", "A", "C", 40, (1, 4)), Lot("u2", "u2", "B", "C", 20, (1, 2))]
    for unl in ({}, {"C": 2}):
        n = net1(unl)
        lp = lp_concentration(n, lots, T=60)
        sim = simulate(n, lots, T=60)
        tot_lp = sum(lp["arrivals"][l.name] for l in lots)
        tot_sim = sum(sim["arrivals"][l.name] for l in lots)
        assert abs(tot_lp.sum() - 60) < 1e-6 and tot_sim.sum() == 60
        lim = unl.get("C", 5)
        assert tot_lp.max() <= lim + 1e-6 and tot_sim.max() <= lim + 1e-9, (tot_lp.max(), tot_sim.max())
        print(f"выгрузка {unl or 'без ограничения'}: LP макс {tot_lp.max():.1f}/сут, симуляция макс {tot_sim.max():.0f}/сут; "
              f"окна LP {[window(lp['arrivals'][l.name], total=l.echelons) for l in lots]}, "
              f"симуляция {[window(sim['arrivals'][l.name], total=l.echelons) for l in lots]}")


def test_undelivered_window():
    p = np.zeros(10); p[2] = 5
    assert window(p, total=100) == (3, None)
    print("окно от полного спроса: доставлено 5 из 100 → (3, None)")


if __name__ == "__main__":
    test_fractional_capacity()
    test_unload_and_balance()
    test_undelivered_window()
    print("OK")
