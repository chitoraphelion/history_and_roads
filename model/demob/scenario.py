"""Возвращение с Западного фронта в губернии Казанского округа."""

from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import yaml

import demand as D
import engine_demob as E
import net1918 as N
import places as P

ROOT = Path(__file__).resolve().parents[2]
with (ROOT / "data/demob/inputs_sources.yaml").open(encoding="utf-8") as f:
    SRC = yaml.safe_load(f)

T = 240
FRONT = "Западный"
STATIONS = P.FRONT_STATIONS[FRONT]
FRONT_STOCK = next(row["value"] for row in SRC["army_strength"]
                   if row["metric"] == "military_subtotal" and row["area"] == FRONT
                   and row["source_id"] == "csu" and row["date"] == "1917-09-01")
FRONT_PLAN = next(row["value"] for row in SRC["transport_plan"]
                  if row["metric"] == "demobilization_echelons_per_day" and row["area"] == "Западный фронт")
ALL_FRONTS_PLAN = sorted(
    row["value"] for row in SRC["transport_plan"]
    if row["metric"] in {"demobilization_echelons_per_day", "demobilization_trains_per_day"}
    and row["area"].startswith("Все фронты")
)
TABLE40 = {g: v["thousand_called_up"] for g, v in SRC["table40"].items()}
MAPPED = sum(n for g, n in TABLE40.items() if P.NODE[g])
KVO_SHARE = sum(TABLE40[g] for g in P.KVO) / MAPPED

# Никакая из этих величин не задана как наблюдение зимы 1917/18 г.
BASE = dict(people=700_000, q=1000, gamma=0.5, speed=150, quota=1.0,
            early_share=0.10, january_shift=13, spread=7, minsk_share=0.25,
            home_bias=1.0, relocate=False, ferry=1.0)
RANGES = dict(people=(400_000, 1_000_000), q=(600, 1400), gamma=(0.2, 0.8),
              speed=(100, 225), quota=(0.65, 1.35), early_share=(0.0, 0.2),
              january_shift=(0, 13), spread=(1, 14), minsk_share=(0.15, 0.55), home_bias=(0.7, 1.3))

# Проверка иной географии спроса внутри округа при том же общем объёме.
NORTHEAST = {"Вятская", "Казанская", "Пермская", "Уфимская"}
# Узлы западнее намеченных станций, через которые не разрешаем обходы в тыл.
WESTERN_DETOURS = {"vilna", "baranovichi", "brest", "pinsk"}
# Условный перенос пунктов посадки в тыл, если исходные станции недоступны.
EASTERN_TERMINALS = {"polotsk": "vitebsk", "molodechno": "orsha", "minsk": "orsha", "luninets": "gomel"}


def release_profile(p, profile):
    """Накопленная доля людей, готовых к посадке к концу дня."""
    days = np.arange(T)
    start = D.day(1917, 11, 23)
    end = D.day(1918, 4, 12)
    if profile == "early":
        feb = D.day(1918, 2, 18)
        return np.interp(days, [start - 1, feb, end], [0, 0.75, 1])
    if profile != "orders":
        raise ValueError(profile)

    schedule = [r for r in SRC["release_schedule"] if r["share_percent"] is not None]
    weight = sum(r["share_percent"] for r in schedule)
    early_end = D.day(1918, 1, 10)
    release = p["early_share"] * np.interp(days, [start - 1, early_end], [0, 1])
    for row in schedule:
        share = (1 - p["early_share"]) * row["share_percent"] / weight
        if row["order_date"] is None:
            march = D.day(1918, 3, 9)
            release += share * np.interp(days, [march - 1, end], [0, 1])
        else:
            order = date.fromisoformat(row["order_date"])
            lag = 6 + (p["january_shift"] if order.month == 1 else 0)
            first = (order - D.DAY0).days + lag
            release += share * np.clip((days - first + 1) / p["spread"], 0, 1)
    return np.minimum(release, 1)


def build_flows(p, profile):
    shares, _ = D.home_shares(
        {g: TABLE40[g] * (p["home_bias"] if g in NORTHEAST else 1) for g in P.KVO}
    )
    ready = release_profile(p, profile)
    origins = defaultdict(float)
    for station, access in STATIONS:
        origin_share = p["minsk_share"] if station == "minsk" else (1 - p["minsk_share"]) / (len(STATIONS) - 1)
        terminal = EASTERN_TERMINALS[station] if p["relocate"] else station
        origins[terminal, access] += origin_share
    flows = []
    for (station, access), origin_share in origins.items():
        for node, share in shares.items():
            n = p["people"] * KVO_SHARE * origin_share * share
            flows.append(E.Flow(f"{station}→{node}", station, node, n, n * ready, access=access))
    return flows


def network(p):
    edges = [edge for edge in N.edges() if not WESTERN_DETOURS.intersection(edge[:2])]
    return E.Net(edges, speed=p["speed"], factor=p["gamma"],
                 overrides={("saratov", "pokrovsk"): p["ferry"]})


def budget(p):
    """Доля плановых отправлений фронта при пропорциональном распределении мест."""
    return FRONT_PLAN * KVO_SHARE * p["quota"]
