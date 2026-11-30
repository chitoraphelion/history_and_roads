"""Подложка: исторические границы (aourednik/historical-basemaps) + схематические зоны контроля 1919/1921.

Выход: site/data/geo.js  (window.GEO = {1914: {...}, 1919: {...}, 1921: {...}})
"""
import json
import os

from shapely.geometry import LineString, MultiPoint, Point, box, mapping, shape
from shapely.ops import unary_union, voronoi_diagram

import core
import network_data as ND
import scenarios as SC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BBOX = box(15, 35, 145, 72)
SIMPL = 0.04

# Исправление подписей и анахронизмов подложки
LABEL_1914 = {"Russian Empire": "Российская империя", "Finland": "Великое княжество Финляндское (в составе империи)",
              "Georgia": "Российская империя", "Azerbaijan": "Российская империя", "Armenia": "Российская империя",
              "Sakhalin (RU)": "Российская империя", "Manchu Empire": "Китайская республика",
              "German Empire": "Германская империя", "Austro-Hungarian Empire": "Австро-Венгрия",
              "Ottoman Empire": "Османская империя", "Persia": "Персия", "Romania": "Румыния",
              "Mongolia": "Монголия", "Xinjiang": "Синьцзян", "Empire of Japan": "Японская империя",
              "Sweden": "Швеция", "Norway": "Норвегия", "Afghanistan": "Афганистан"}
LABEL_1921 = {"USSR": "РСФСР", "Ukraine": "Украинская ССР", "White Russia": "Белорусская ССР",
              "South Russia": "РСФСР", "Far Eastern SSR": "Дальневосточная республика",
              "Georgia": "Грузинская ССР", "Azerbaijan": "Азербайджанская ССР", "Armenia": "ССР Армения",
              "Poland": "Польша", "Lithuania": "Литва", "Latvia": "Латвия", "Estonia": "Эстония",
              "Finland": "Финляндия", "Romania": "Румыния", "Manchuria": "Китай (Маньчжурия)",
              "Chinese Warlords": "Китай", "Mongolia": "Монголия", "Xinjiang": "Синьцзян",
              "Empire of Japan": "Японская империя", "Ottoman Sultanate": "Турция", "Iran": "Персия",
              "Afghanistan": "Афганистан", "Sweden": "Швеция", "Norway": "Норвегия", "Germany": "Германия",
              "East Prussia": "Германия (Вост. Пруссия)", "Czechoslovakia": "Чехословакия", "Hungary": "Венгрия"}
EMPIRE_1914 = {"Russian Empire", "Finland", "Georgia", "Azerbaijan", "Armenia", "Sakhalin (RU)"}


def load(year):
    d = json.load(open(os.path.join(ROOT, "data", "raw", f"world_{year}.geojson")))
    out = []
    for f in d["features"]:
        if not f["geometry"]:
            continue
        g = shape(f["geometry"]).buffer(0)
        if not g.intersects(BBOX):
            continue
        g = g.intersection(BBOX).simplify(SIMPL, preserve_topology=True)
        if g.is_empty or g.area < 0.05:
            continue
        out.append((f["properties"].get("NAME") or "", g))
    return out


def rings(g):
    polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
    res = []
    for p in polys:
        res.append([[round(x, 2), round(y, 2)] for x, y in p.exterior.coords])
    return res


def lines(g):
    if g.is_empty:
        return []
    geoms = [g] if g.geom_type == "LineString" else list(getattr(g, "geoms", []))
    out = []
    for x in geoms:
        if x.geom_type == "LineString":
            out.append([[round(a, 2), round(b, 2)] for a, b in x.coords])
        elif x.geom_type == "MultiLineString":
            out += lines(x)
    return out


def kvzhd_strip():
    pts = [ND.NODES[k] for k in ("karymskaya", "manchuria", "harbin", "pogranichnaya", "nikolsk")]
    return LineString([(p[2], p[1]) for p in pts]).buffer(0.45)


def voronoi_zones(year, mask):
    pts = {k: Point(v[2], v[1]) for k, v in ND.NODES.items()}
    vd = voronoi_diagram(MultiPoint(list(pts.values())), envelope=BBOX.buffer(5))
    by_reg = {}
    for cell in vd.geoms:
        for k, p in pts.items():
            if cell.contains(p):
                by_reg.setdefault(core.regime_of(year, k), []).append(cell)
                break
    zones = {r: unary_union(c).intersection(mask).simplify(SIMPL) for r, c in by_reg.items()}
    return {r: z for r, z in zones.items() if not z.is_empty}


def front_lines(year, zones):
    out = []
    regs = list(zones)
    for i, a in enumerate(regs):
        for b in regs[i + 1:]:
            if core.link_factor(year, a, b) > 0:
                continue
            if year == 1919 and not ({a, b} & {"RED", "AFSR"}):
                continue  # рисуем только фронты Гражданской войны с участием РСФСР и ВСЮР
            inter = zones[a].boundary.intersection(zones[b].boundary)
            ls = lines(inter.simplify(SIMPL) if not inter.is_empty else inter)
            ls = [l for l in ls if len(l) >= 2]
            if ls:
                out.append(dict(a=a, b=b, lines=ls))
    return out


def main():
    b14 = load(1914)
    b20 = load(1920)
    geo = {}
    # 1914
    geo[1914] = dict(countries=[dict(name=LABEL_1914.get(n, n), empire=n in EMPIRE_1914, rings=rings(g))
                                for n, g in b14])
    # 1919: подложка 1914, зоны контроля — Вороной по станциям внутри контура империи + полоса КВЖД
    mask = unary_union([g for n, g in b14 if n in EMPIRE_1914] + [kvzhd_strip()])
    z19 = voronoi_zones(1919, mask)
    geo[1919] = dict(countries=[dict(name=LABEL_1914.get(n, n), empire=n in EMPIRE_1914, rings=rings(g))
                                for n, g in b14 if n not in EMPIRE_1914],
                     zones=[dict(regime=r, rings=rings(z)) for r, z in z19.items()],
                     fronts=front_lines(1919, z19))
    # 1921: подложка 1920 с исправленными подписями; Закавказье/Турция — по 1914 (в файле 1920 — границы Севра)
    ccs = []
    for n, g in b20:
        if n in ("Armenia", "Ottoman Sultanate", "Syria (France)", "Mesopotamia (GB)", "Georgia", "Azerbaijan"):
            continue
        ccs.append(dict(name=LABEL_1921.get(n, n), soviet=n in ("USSR", "Ukraine", "White Russia", "South Russia"),
                        rings=rings(g)))
    for n, g in b14:
        if n in ("Armenia", "Georgia", "Azerbaijan"):
            ccs.append(dict(name=LABEL_1921[n], soviet=True, rings=rings(g)))
        if n == "Ottoman Empire":
            ccs.append(dict(name="Турция (правительство в Ангоре)", soviet=False, rings=rings(g)))
    z21 = voronoi_zones(1921, mask)
    pri = z21.get("PRIAMUR")
    geo[1921] = dict(countries=ccs,
                     zones=[dict(regime="PRIAMUR", rings=rings(pri))] if pri is not None else [],
                     fronts=[f for f in front_lines(1921, z21) if "PRIAMUR" in (f["a"], f["b"])])
    with open(os.path.join(ROOT, "site", "data", "geo.js"), "w") as f:
        f.write("window.GEO=")
        json.dump(geo, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")
    print({y: (len(v["countries"]), len(v.get("zones", [])), len(v.get("fronts", []))) for y, v in geo.items()})


if __name__ == "__main__":
    main()
