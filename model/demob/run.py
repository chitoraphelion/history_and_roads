"""Прогон Западный фронт → Казанский округ. Запуск: python model/demob/run.py."""

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy.stats import qmc

import demand as D
import engine_demob as E
import net1918 as N
import scenario as S

OUTPUT = S.ROOT / "docs/demob_results.json"
PROFILES = ("orders", "early")
DATES = {"brest": D.day(1918, 3, 3), "april12": D.day(1918, 4, 12), "may1": D.day(1918, 5, 1)}
SAMPLE_SIZE = 16
FERRY_DESTINATIONS = {"astrakhan", "uralsk"}


def summarize(arrivals, people):
    daily = np.sum(list(arrivals.values()), axis=0)
    cumulative = np.cumsum(daily)
    return {
        "by": {key: float(cumulative[t] / people) for key, t in DATES.items()},
        "median": quantile(cumulative, people, 0.5),
        "p90": quantile(cumulative, people, 0.9),
        "total_arrived": float(cumulative[-1]),
        "mean_day": float(np.arange(len(daily)) @ daily / cumulative[-1]) if cumulative[-1] > 0 else None,
    }


def quantile(cumulative, people, proportion):
    target = proportion * people - 1e-6
    return int(np.searchsorted(cumulative, target)) if cumulative[-1] >= target else None


def calculate(case):
    label, profile, p, dt, routes, detailed = case
    net = S.network(p)
    flows = S.build_flows(p, profile)
    total = sum(f.people for f in flows)
    ferry_flows = [f for f in flows if f.dst in FERRY_DESTINATIONS]
    ferry_people = sum(f.people for f in ferry_flows)
    assert all(abs(f.people - f.release[-1]) < 1e-6 for f in flows)
    assert len({f.key for f in flows}) == len(flows)
    quota = S.budget(p)
    free = E.free_arrivals(net, flows, S.T, dt=dt)
    result = {"A": summarize(free, total), "params": p, "profile": profile, "name": label, "dt": dt,
              "routes": routes, "ferry_people": ferry_people}
    for step, limit in (("B", None), ("C", quota)):
        solved = E.solve(net, flows, S.T, p["q"], budget=limit, dt=dt, k_routes=routes)
        queues = np.sum(list(solved["queue"].values()), axis=0)
        assert np.isclose(sum(solved["undelivered"].values()) + sum(a.sum() for a in solved["arrivals"].values()),
                          total, rtol=1e-9)
        assert all(load <= net.cap(*arc, day * dt) + 1e-6 for (arc, day), load in solved["load"].items())
        if limit is not None:
            assert np.max(np.sum(list(solved["boarded"].values()), axis=0)) <= limit * p["q"] * dt + 1e-6
        result[step] = summarize(solved["arrivals"], total)
        result[step].update(peak_queue=float(queues.max()),
                            waiting_days=float(queues @ np.minimum(dt, S.T - np.arange(len(queues)) * dt) / total),
                            left_at_source=float(queues[-1]))
        ferry = summarize({f.key: solved["arrivals"][f.key] for f in ferry_flows}, ferry_people)
        result[step]["ferry_p90"] = ferry["p90"]
        if detailed:
            daily = np.sum(list(solved["arrivals"].values()), axis=0)
            result[step]["daily"] = daily.tolist()
            active = Counter(arc for arc, _ in solved["dual"])
            result[step]["lines"] = [
                {"line": f"{N.name(a)} → {N.name(b)}", "days": days * dt, "trains": net.cap(a, b, 0)}
                for (a, b), days in active.most_common(6)
            ]
    if detailed:
        result["A"]["daily"] = np.sum(list(free.values()), axis=0).tolist()
        result["ready"] = S.release_profile(p, profile).tolist()
    result.update(people=total, departures_per_day=quota, people_per_day=quota * p["q"])
    return result


def cases():
    for profile in PROFILES:
        yield "Базовый", profile, S.BASE, 1, 2, True
        yield "Шаг двое суток", profile, S.BASE, 2, 2, False
        yield "До четырёх маршрутов", profile, S.BASE, 1, 4, False
        yield "Посадка восточнее", profile, dict(S.BASE, relocate=True), 1, 2, False
        yield "Больше места для округа", profile, dict(S.BASE, quota=1.35), 1, 2, False
        yield "Больше места на линиях", profile, dict(S.BASE, gamma=0.8), 1, 2, False
        yield "Зимнее снижение на переправе", profile, dict(S.BASE, ferry=0.65), 1, 2, False
        yield "Резкое ограничение переправы", profile, dict(S.BASE, ferry=0.10), 1, 2, False
        demand_low = dict(S.BASE, people=400_000, q=1400, gamma=0.8, speed=225, quota=1.35)
        demand_high = dict(S.BASE, people=1_000_000, q=600, gamma=0.2, speed=100, quota=0.65)
        yield "Малый спрос и высокие мощности", profile, demand_low, 1, 2, False
        yield "Большой спрос и низкие мощности", profile, demand_high, 1, 2, False

    sampler = qmc.LatinHypercube(d=len(S.RANGES), seed=1918)
    for i, sample in enumerate(sampler.random(SAMPLE_SIZE), 1):
        p = dict(S.BASE)
        for (key, (lo, hi)), value in zip(S.RANGES.items(), sample):
            p[key] = lo + value * (hi - lo)
        p["january_shift"] = 13 if p["january_shift"] >= 6.5 else 0
        p["spread"] = int(round(p["spread"]))
        for profile in PROFILES:
            # Одни и те же параметры транспорта на каждом из двух профилей подачи спроса.
            # Двое суток для перебора, один день для контрольных и основных прогонов.
            yield f"Перебор {i}", profile, p, 2, 2, False


def main():
    with ProcessPoolExecutor(max_workers=3) as pool:
        runs = []
        for result in pool.map(calculate, cases()):
            runs.append(result)
            print(result["name"], result["profile"], result["C"]["p90"], flush=True)
    data = {
        "day0": D.DAY0.isoformat(), "dates": {key: D.date_of(day).isoformat() for key, day in DATES.items()},
        "horizon": S.T, "front_stock": S.FRONT_STOCK, "front_plan": S.FRONT_PLAN,
        "all_fronts_plan": S.ALL_FRONTS_PLAN, "district_share": S.KVO_SHARE,
        "ranges": S.RANGES, "sample_size_per_profile": SAMPLE_SIZE, "runs": runs,
    }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
