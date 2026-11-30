"""Проверки календаря погрузки и баланса пассажиров для поэтапного расчёта."""

import numpy as np

from engine_demob import Flow, Net, free_arrivals, solve


def test_unconstrained_timing():
    net = Net([("a", "b", 10, 10, "test")], speed=100, factor=1)
    flows = [Flow("a→b", "a", "b", 100, np.array([0., 100., 100., 100.]))]
    for dt in (1, 2):
        lp = solve(net, flows, 4, 100, dt=dt)
        predicted = free_arrivals(net, flows, 4, dt=dt)
        np.testing.assert_allclose(lp["arrivals"]["a→b"], predicted["a→b"])
        assert lp["arrivals"]["a→b"][2] == 100
        assert np.max(lp["queue"]["a→b"]) == 0


def test_departures_and_carry_over():
    net = Net([("a", "b", 100, 10, "test")], speed=100, factor=1)
    flows = [Flow("a→b", "a", "b", 250, np.array([0., 250., 250.]))]
    lp = solve(net, flows, 3, 100, budget=1, dt=1)
    np.testing.assert_allclose(lp["boarded"]["a→b"], [0, 100, 100])
    np.testing.assert_allclose(lp["queue"]["a→b"], [0, 150, 50])
    np.testing.assert_allclose(lp["arrivals"]["a→b"], [0, 0, 100, 100])
    assert lp["undelivered"]["a→b"] == 50


if __name__ == "__main__":
    test_unconstrained_timing()
    test_departures_and_carry_over()
    print("OK")
