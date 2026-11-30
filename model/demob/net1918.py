"""Железнодорожная сеть зимы 1917/18 г. для расчёта демобилизации.

Основа — схематический граф model/network_data.py (узлы — крупные станции, рёбра — магистрали, класс и год открытия).
Берём линии, открытые к концу 1917 г.

Пропускная способность линии — число воинских поездов в сутки в одну сторону:
  1) если линия есть в сети расчёта 1914 г. (model/mob/scenario1914.py), берём оттуда число воинских поездов
     при полной готовности дороги (Зайончковский, с. 136; Ушаков, с. 37—39, 112—114);
  2) для цепочек, которые в двух графах разбиты на участки по-разному, — то же число по названной дороге (CHAIN);
  3) для остальных линий — число по классу линии (CLASS_TRAINS), это наше допущение.
Доступная для демобилизуемых мощность зимой 1917/18 г. задаётся в scenario.py общим множителем.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "mob"))
import network_data as ND  # noqa: E402

DETOUR = 1.15          # надбавка к расстоянию по прямой на извилистость пути (как в расчёте 1914 г.)
YEAR = 1917            # линии, открытые не позже этого года

# Воинских поездов в сутки в одну сторону по классу линии (допущение для линий без данных из источников)
CLASS_TRAINS = {"A": 20, "B": 12, "C": 8, "D": 2}

# Цепочки участков общей сети, которые в сети 1914 г. заданы одним участком другой нарезки
# (значение — воинских поездов в сутки по той же дороге, Зайончковский, с. 136)
CHAIN = {
    ("msk", "tver"): 12, ("tver", "bologoe"): 12, ("bologoe", "spb"): 12,            # Николаевская
    ("vyatka", "bui"): 8, ("bui", "vologda"): 8, ("bui", "yaroslavl"): 8,            # Северные (Пермь—Вятка—Буй)
    ("vologda", "zvanka"): 8,
    ("smolensk", "orsha"): 30, ("orsha", "minsk"): 30,                               # Александровская
    ("likhaya", "rostov"): 10, ("povorino", "likhaya"): 10,                         # Юго-Восточные
    ("rostov", "tikhoretskaya"): 20, ("tikhoretskaya", "armavir"): 20,             # Владикавказская
    ("armavir", "minvody"): 20, ("minvody", "beslan"): 20, ("beslan", "grozny"): 20,
    ("grozny", "petrovsk"): 20, ("tikhoretskaya", "ekaterinodar"): 20,
    ("luninets", "pinsk"): 16, ("pinsk", "brest"): 16,                              # Полесские
    ("nnovgorod", "vladimir"): 16, ("vladimir", "msk"): 16,                         # Нижегородская
    ("ekaterinburg", "chelyabinsk"): 6, ("zlatoust", "chelyabinsk"): 12, ("ufa", "zlatoust"): 12,
}

# Линии, которых нет в схематическом графе (открыты до 1917 г.)
EXTRA_NODES = {"astrakhan": ("Астрахань", 46.35, 48.04, 150),
               "pokrovsk": ("Покровская слобода (левый берег у Саратова)", 51.48, 46.12, 30)}
# Переправа у Саратова (паром Увек — Сазанка; Опалев 2014) выделена отдельным ребром, чтобы её пропускную способность
# делили линии на Уральск и на Астрахань. Число поездов — как в расчёте 1914 г. для Покровск—Саратов (4, допущение).
EXTRA_EDGES = [("saratov", "pokrovsk", "F", None), ("pokrovsk", "uralsk", "C", None),
               ("pokrovsk", "astrakhan", "C", 1909)]   # Рязано-Уральская: Покровск — Красный Кут — Астрахань
REMOVE = {frozenset(("saratov", "uralsk"))}             # заменено ребрами через Покровск
CLASS_TRAINS_F = 4                                      # паромная переправа


def coord(n):
    if n in EXTRA_NODES:
        return EXTRA_NODES[n][1], EXTRA_NODES[n][2]
    return ND.NODES[n][1], ND.NODES[n][2]


def name(n):
    return EXTRA_NODES[n][0] if n in EXTRA_NODES else ND.NODES[n][0]


def km(u, v):
    (a, b), (c, d) = coord(u), coord(v)
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h)) * DETOUR


def sourced_1914():
    """Участки сети 1914 г. с числом воинских поездов и ссылкой на источник."""
    import scenario1914 as S14
    out = {}
    for s in S14.SECTIONS:
        full = s.pairs if s.pairs is not None else S14.ROADS[s.road].full
        out[frozenset((s.u, s.v))] = (full, S14.ROADS[s.road].name, s.src or S14.ROADS[s.road].src)
    return out


def edges():
    """Список рёбер: (u, v, км, поездов в сутки по 1914 г., откуда число)."""
    src = sourced_1914()
    chain = {frozenset(k): v for k, v in CHAIN.items()}
    out = []
    for (u, v, cls, built) in list(ND.EDGES) + EXTRA_EDGES:
        if built and built > YEAR:
            continue
        k = frozenset((u, v))
        if k in REMOVE:
            continue
        if cls == "F":
            trains, origin = CLASS_TRAINS_F, "переправа у Саратова (1914: 4 поезда, допущение)"
        elif k in src:
            trains, origin = src[k][0], f"1914: {src[k][1]}"
        elif k in chain:
            trains, origin = chain[k], "1914: та же дорога"
        else:
            trains, origin = CLASS_TRAINS[cls], f"класс {cls}"
        out.append((u, v, km(u, v), float(trains), origin))
    return out
