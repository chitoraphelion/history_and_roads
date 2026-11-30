"""docs/kvo_1914.md + docs/kvo_model.json → HTML-страница отчёта по Казанскому округу.

  python tools/build_kvo_report.py site/kvo_1914.html --standalone   # страница для site/
  python tools/build_kvo_report.py out.html                          # фрагмент для публикации (без <html>)
Текст — в docs/kvo_1914.md; числа вида {{ключ}} и рисунки {{fig:имя}} подставляются из расчёта.
"""
import json
import math

import numpy as np
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "model", "mob"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import kvo as K  # noqa: E402
import scenario1914 as SC  # noqa: E402
from build_interpretation import convert  # noqa: E402

D = json.load(open(os.path.join(ROOT, "docs", "kvo_model.json")))
B = D["base"]
LAD = B["ladder"]
esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;")
pct = lambda x: str(int(round(100 * x)))
ru = lambda x: (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


# ------------------------------------------------------------------ числа для текста
def L_(r, u, k):
    v = r["res"][u][k]["last"]
    return v if v is not None else 99


def lotmax(r, *prefixes):
    v = [x for k, x in r.get("lots", {}).items() if k.startswith(prefixes)]
    return 99 if (not v or None in v) else max(v)


lot48 = lambda r: lotmax(r, "XXIV к., 48")
XVI_TROOPS = ("XVI к., 41", "XVI к., 45", "XVI к., 47")

STATEMENTS = [
    ("Последний эшелон XVI корпуса выгружается не раньше М21", lambda r: L_(r, "XVI", "C") >= 21),
    ("Без ограничений на линиях (шаг А) последний эшелон XVI корпуса выгружается не раньше М20", lambda r: L_(r, "XVI", "A") >= 20),
    ("К началу М24 выгрузка XVI корпуса не закончена (необходимое условие для свидетельства Айрапетова)",
     lambda r: L_(r, "XVI", "C") >= 24),
    ("Очередь на линиях, по которым идёт XVI корпус, сдвигает его последний эшелон не больше чем на трое суток (шаг Б по сравнению с шагом А)",
     lambda r: L_(r, "XVI", "B") - L_(r, "XVI", "A") <= 3),
    ("Перевозки других армий сдвигают последний эшелон XVI корпуса не больше чем на сутки (шаг В по сравнению с шагом Б)",
     lambda r: L_(r, "XVI", "C") - L_(r, "XVI", "B") <= 1),
    ("К началу М19 выгружено меньше половины эшелонов XXIV корпуса", lambda r: r["res"]["XXIV"]["C"]["by_m19"] < 0.5),
    ("К началу М19 XXIV корпус выгружен не полностью", lambda r: L_(r, "XXIV", "C") >= 19),
    ("Последний эшелон 48-й дивизии выгружен не позже М22", lambda r: lot48(r) <= 22),
    ("При кратчайших маршрутах и пропуске поездов в порядке подхода XVI корпус заканчивает выгрузку не меньше чем на трое суток позже",
     lambda r: L_(r, "XVI", "F") - L_(r, "XVI", "C") >= 3),
]
# Согласие с планом 1912 г. (Зайончковский, с. 259) с допуском двое суток по каждой категории частей XVI корпуса:
# полки и батареи — до М22, парки — до М24, тыловые учреждения — до М25.
PLAN_OK = lambda r: (lotmax(r, *XVI_TROOPS) <= 24 and lotmax(r, "XVI к., парки") <= 26 and lotmax(r, "XVI к., тылы") <= 27)


def mc_runs():
    return [r for r in D.get("mc", []) if "res" in r]


def values():
    V = {}
    for u, key in (("XVI", "xvi"), ("XXIV", "xxiv")):
        for step in "ABC":
            s = LAD[u][step]
            pre = f"{key}_{step}_" if step != "C" else f"{key}_"
            V[pre + "first"], V[pre + "last"] = s["first"], s["last"]
            V[pre + "by24"], V[pre + "by19"] = pct(s["by_m24"]), pct(s["by_m19"])
        V[f"{key}_F_last"], V[f"{key}_F_by24"] = B["fifo"][u]["last"], pct(B["fifo"][u]["by_m24"])
        d = LAD[u]["B"]["last"] - LAD[u]["A"]["last"]
        V[f"{key}_BA"] = sut(d)
    lift = {r["line"]: r for r in B["lift"]}
    V.update(lift_kazan_n=lift["Казань — Рузаевка"]["echelons"], lift_kazan_d=ru(lift["Казань — Рузаевка"]["days"]),
             lift_perm_n=lift["Пермь — Вятка"]["echelons"], lift_perm_d=ru(round(lift["Пермь — Вятка"]["days"])))
    lots = {r["name"]: r for r in B["lots"]}
    V["l48_last"] = lots["XXIV к., 48 пд"]["last"]
    rows = []
    for nm, title in (("XVI к., 41 пд", "41-я пехотная дивизия"), ("XVI к., 45 пд", "45-я пехотная дивизия"),
                      ("XVI к., 47 пд", "47-я пехотная дивизия"), ("XVI к., парки", "Парки корпуса"), ("XVI к., тылы", "Тыловые учреждения")):
        r = lots[nm]
        span = f"М{r['first']}" if r["first"] == r["last"] else f"М{r['first']}–М{r['last']}"
        rows.append(f"| {title} | {r['origin']} | М{r['plan'][0]}–М{r['plan'][1]} | {span} |")
    V["lots_xvi"] = "\n".join(rows)
    wi = {r["key"]: r["corps"] for r in B["whatif"]}
    for k, name in (("kazan_x2", "kazan"), ("east_x2", "east"), ("ready_m2", "ready2"), ("ready_mvo", "mvo"),
                    ("ready_mvo_east", "mvo_east"), ("ready_mvo_x10", "mvo_x10"), ("all_x10", "x10"), ("speed325", "speed")):
        V[f"wi_{name}_xvi"] = wi[k]["XVI"]["last"]
        V[f"wi_{name}_xxiv"] = wi[k]["XXIV"]["last"]
    g = LAD["XVI"]["C"]["last"] - wi["ready_mvo"]["XVI"]["last"]
    V["wi_mvo_gain"] = "всего " + sut(g) if g > 0 else "отсутствует"
    mc = mc_runs()
    if mc:
        ok = [r for r in mc if PLAN_OK(r)]
        V.update(mc_n=len(mc), mc_ok=len(ok), mc_bad=len(mc) - len(ok))
        V["mc_table"] = "\n".join(f"| {t} | {sum(1 for r in ok if f(r))} | {sum(1 for r in mc if f(r))} |" for t, f in STATEMENTS)
        for i, (_, f) in enumerate(STATEMENTS):
            V[f"mc_k{i}"] = sum(1 for r in ok if f(r))
        c = sorted(L_(r, "XVI", "C") for r in ok)
        V.update(mc_c_min=c[0], mc_c_med=int(np.median(c)), mc_c_max=c[-1],
                 mc_all_min=min(L_(r, "XVI", "C") for r in mc), mc_xxiv_min=min(L_(r, "XXIV", "C") for r in mc),
                 mc_xxiv19_max=pct(max(r["res"]["XXIV"]["C"]["by_m19"] for r in ok)),
                 mc_air=sum(1 for r in ok if L_(r, "XVI", "C") >= 24))
    if mc:
        V["mc_k1_all"] = sum(1 for r in mc if STATEMENTS[1][1](r))
    if "corner" in D:
        V["corner_xvi"], V["corner_xxiv"] = D["corner"]["res"]["XVI"]["C"]["last"], D["corner"]["res"]["XXIV"]["C"]["last"]
    V["xvi_F_left24"] = int(round(130 * (1 - B["fifo"]["XVI"]["by_m24"])))
    V["wi_east_xxiv"] = {r["key"]: r["corps"] for r in B["whatif"]}["east_x2"]["XXIV"]["last"]
    oat = {r["label"]: r["res"] for r in D.get("oat", []) if "res" in r}
    for k in ("speed", "cap", "cap_east", "ech", "kvo_shift"):
        for e in ("lo", "hi"):
            V[f"oat_{k}_{e}"] = oat[f"{k}={e}"]["XVI"]["C"]["last"]
    return V


def sut(d):
    d = int(d)
    if d == 0:
        return "ноль суток"
    w = {1: "одни сутки", 2: "двое суток", 3: "трое суток", 4: "четверо суток", 5: "пять суток", 6: "шесть суток", 7: "семь суток"}
    return w.get(d, f"{d} суток")


# ------------------------------------------------------------------ рисунки (SVG)
def fig(svg, caption, legend=()):
    leg = ""
    if legend:
        leg = '<div class="legend">' + "".join(f'<span><i class="sw {c}"></i>{esc(t)}</span>' for c, t in legend) + "</div>"
    return f'<figure class="chart"><div class="svgwrap">{svg}</div>{leg}<figcaption>{caption}</figcaption></figure>'


def fig_map():
    W, H = 760, 430
    lon0, lon1, lat0, lat1 = 19.0, 58.5, 46.8, 60.4
    kx = W / ((lon1 - lon0) * math.cos(math.radians(53)))
    ky = H / (lat1 - lat0)
    k = min(kx, ky)
    def xy(n):
        la, lo = n if isinstance(n, tuple) else SC.coord(n)
        return (lo - lon0) * math.cos(math.radians(53)) * k, (lat1 - la) * k
    L, net = K.build(dict(K.BASE))
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Карта маршрутов корпусов Казанского округа">']
    for sec in net.sections:
        (x1, y1), (x2, y2) = xy(sec.u), xy(sec.v)
        if all(-5 <= v <= W + 5 for v in (x1, x2)) and all(-5 <= v <= H + 5 for v in (y1, y2)):
            s.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" class="rail"/>')
    seen = set()
    for unit, cls in (("XXIV", "r2"), ("XVI", "r1")):
        for l in L:
            if l.unit != unit or "парки" in l.name or "тылы" in l.name:
                continue
            r = net.routes(l.origin, l.dest, 1, l.forbid_roads)[0]
            pts = " ".join(f"{xy(n)[0]:.0f},{xy(n)[1]:.0f}" for n in r)
            s.append(f'<polyline points="{pts}" class="route {cls}"><title>{esc(l.name)}: {SC.name(l.origin)} — {SC.name(l.dest)}, {round(net.route_km(r))} км</title></polyline>')
    for (u, v, lab, dx, dy) in (("kazan", "ruzaevka", "6 пар в сутки", 12, 10), ("ruzaevka", "ryazan", "", 0, 0), ("perm", "vyatka", "4 пары в сутки", -40, 24)):
        (x1, y1), (x2, y2) = xy(u), xy(v)
        s.append(f'<line x1="{x1:.0f}" y1="{y1:.0f}" x2="{x2:.0f}" y2="{y2:.0f}" class="neck"/>')
        if lab:
            s.append(f'<text x="{(x1 + x2) / 2 + dx:.0f}" y="{(y1 + y2) / 2 + dy:.0f}" class="necklab">{lab}</text>')
    labels = [("kazan", "Казань", 6, -7, "o"), ("penza", "Пенза", 0, -9, "o"), ("tsaritsyn", "Царицын", 7, 4, "o"), ("samara", "Самара", 7, 4, "o"),
              ("perm", "Пермь", -8, -8, "o e"), ("vyatka", "Вятка", -6, -8, "e"), ("msk", "Москва", 6, -7, ""), ("ryazan", "Рязань", -6, -7, "e"),
              ("ruzaevka", "Рузаевка", 0, -8, ""), ("smolensk", "Смоленск", -4, -8, "e"), ("brest", "Брест", -6, -8, "e"),
              ("kiev", "Киев", 7, -6, ""), ("lublin", "Люблин", 0, 18, "d"), ("proskurov", "Проскуров", 8, 12, "d"),
              ((49.12, 24.73), "Галич", -8, 12, "x e"), ("syzran", "Сызрань", 4, 15, ""), ("voronezh", "Воронеж", 7, 4, ""),
              ("bryansk", "Брянск", 6, 14, "")]
    for n, t, dx, dy, kind in labels:
        if n in seen:
            continue
        x, y = xy(n)
        cls = "dest" if "d" in kind else ("orig" if "o" in kind else ("mark" if "x" in kind else "town"))
        s.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{4.5 if cls in ("dest", "orig") else 2.5}" class="{cls}"/>')
        anchor = ' text-anchor="end"' if "e" in kind.split() else ""
        s.append(f'<text x="{x + dx:.0f}" y="{y + dy:.0f}" class="city{" strong" if cls in ("dest", "orig") else ""}"{anchor}>{t}</text>')
    s.append("</svg>")
    return fig("".join(s), "Маршруты дивизий XVI и XXIV корпусов в расчёте. Тёмным выделены две линии с малой пропускной способностью, на которых эшелоны корпусов ждут очереди. "
               "Серым показана остальная сеть модели. Галич — место, где XXIV корпус находился 15 (28) августа.",
               [("c1", "XVI корпус, к Люблину"), ("c2", "XXIV корпус, к Проскурову"), ("cneck", "линии с очередью")])


def axes(W, H, m, x0, x1, y0, y1, xt, yt, xfmt, yfmt, xlab="", ylab=""):
    l, r, t, b = m
    sx = lambda v: l + (W - l - r) * (v - x0) / (x1 - x0)
    sy = lambda v: H - b - (H - t - b) * (v - y0) / (y1 - y0)
    s = []
    for v in yt:
        s.append(f'<line x1="{l}" y1="{sy(v):.1f}" x2="{W - r}" y2="{sy(v):.1f}" class="grid"/>')
        s.append(f'<text x="{l - 6}" y="{sy(v) + 4:.1f}" class="tick" text-anchor="end">{yfmt(v)}</text>')
    for v in xt:
        s.append(f'<line x1="{sx(v):.1f}" y1="{H - b}" x2="{sx(v):.1f}" y2="{H - b + 4}" class="axis"/>')
        s.append(f'<text x="{sx(v):.1f}" y="{H - b + 17}" class="tick" text-anchor="middle">{xfmt(v)}</text>')
    s.append(f'<line x1="{l}" y1="{H - b}" x2="{W - r}" y2="{H - b}" class="axis"/>')
    if xlab:
        s.append(f'<text x="{W - r}" y="{H - 4}" class="axlab" text-anchor="end">{xlab}</text>')
    if ylab:
        s.append(f'<text x="{l - 40}" y="{t - 10}" class="axlab">{ylab}</text>')
    return sx, sy, s


def fig_traj():
    tr = B["traj"]["XVI"]
    W, H, m = 760, 400, (52, 16, 30, 40)
    sx, sy, s0 = axes(W, H, m, 5, 26, 0, 2400, range(6, 27, 2), range(0, 2401, 400), lambda v: f"М{v}", lambda v: f"{v}",
                      "день мобилизации (метка — начало дня)", "осталось до Люблина, км")
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="График движения эшелонов XVI корпуса">']
    s.append(f'<rect x="{sx(24):.1f}" y="{m[2]}" width="{sx(25) - sx(24):.1f}" height="{H - m[2] - m[3]}" class="event"/>')
    s += s0
    cls = lambda name: "c1" if "41" in name else "c2" if "45" in name else "c3" if "47" in name else "c0"
    for t in sorted(tr["trains"], key=lambda t: cls(t["lot"]) != "c0"):
        pts = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in t["pts"])
        s.append(f'<polyline points="{pts}" class="tl {cls(t["lot"])}"/>')
    s.append(f'<text x="{sx(25):.1f}" y="{m[2] - 8}" class="evlab" text-anchor="end">М24: наступление 4-й армии</text>')
    for lot, dx in (("41 пд", 0), ("45 пд", 0), ("47 пд", 0)):
        l = next(x for x in tr["lots"] if lot in x["name"])
        s.append(f'<text x="{sx(l["ready"][0]) - 6:.1f}" y="{sy(l["km"]) + 4:.1f}" class="dlab" text-anchor="end">{l["origin"]}</text>')
    s.append("</svg>")
    return fig("".join(s), "Движение эшелонов XVI корпуса, когда корпус едет один на сети (как на шаге Б, но каждый эшелон идёт "
               "кратчайшим путём; поэтому первый эшелон здесь прибывает на сутки позже, чем в таблице). По горизонтали — дни мобилизации, "
               "по вертикали — оставшийся путь до Люблина. Горизонтальный отрезок ломаной — эшелон стоит: ждёт окончания мобилизации "
               "части или очереди на линию. Наклонный — эшелон идёт со скоростью 250 км в сутки.",
               [("c1", "41-я дивизия (Казань)"), ("c2", "45-я дивизия (Пенза)"), ("c3", "47-я дивизия (Царицын)"), ("c0", "парки и тыловые учреждения (Казань)")])


def fig_cum():
    W, H, m = 760, 330, (44, 14, 34, 70)
    half = (W - 20) / 2
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Доля выгруженных эшелонов по дням">']
    for i, (u, ev, plan) in enumerate((("XVI", [(24, "М24: наступление")], (14, 25)), ("XXIV", [(19, "М19"), (29, "М29")], (20, 40)))):
        ox = i * (half + 20)
        sx, sy, s0 = axes(half, H, m, 10, 32, 0, 1, range(10, 33, 4), (0, 0.25, 0.5, 0.75, 1), lambda v: f"М{v}", lambda v: f"{int(v * 100)}%")
        g = [f'<g transform="translate({ox:.0f},0)">']
        for d, lab in ev:
            g.append(f'<rect x="{sx(d):.1f}" y="{m[2]}" width="{sx(d + 1) - sx(d):.1f}" height="{H - m[2] - m[3]}" class="event"/>')
            g.append(f'<text x="{sx(d + 0.5):.1f}" y="{m[2] - 6}" class="evlab" text-anchor="middle">{lab}</text>')
        g += s0
        p0, p1 = plan
        yb = H - m[3] + 36
        g.append(f'<line x1="{sx(p0):.1f}" y1="{yb}" x2="{sx(min(p1 + 1, 32)):.1f}" y2="{yb}" class="planbar"/>')
        g.append(f'<text x="{sx(p0) - 6:.1f}" y="{yb + 4}" class="dlab" text-anchor="end">план</text>')
        g.append(f'<text x="{sx(min(p1 + 1, 32)) + 6:.1f}" y="{yb + 4}" class="dlab">{"" if p1 + 1 <= 32 else "до "}М{p1}</text>' if p1 + 1 <= 32 else
                 f'<text x="{sx(min(p1 + 1, 32)) - 4:.1f}" y="{yb - 7}" class="dlab" text-anchor="end">до М{p1}</text>')
        for key, cls, src in (("A", "lA", LAD[u]["A"]["cum"]), ("F", "lF", None), ("C", "lC", LAD[u]["C"]["cum"])):
            if src is None:
                continue
            pts = " ".join(f"{sx(d + 2):.1f},{sy(v):.1f}" for d, v in enumerate(src) if 10 <= d + 2 <= 32)
            g.append(f'<polyline points="{pts}" class="ln {cls}"/>')
        g.append(f'<text x="{half - m[1] - 4:.0f}" y="{H - m[3] - 10}" class="ptitle" text-anchor="end">{u} корпус</text>')
        g.append("</g>")
        out += g
    out.append("</svg>")
    return fig("".join(out), "Доля выгруженных эшелонов XVI и XXIV корпусов к началу каждого дня на шагах А и В. Расстояние между кривыми по горизонтали — задержка "
               "в очередях на линиях.",
               [("lC", "все перевозки одновременно (шаг В)"), ("lA", "только мобилизация и путь (шаг А)"), ("planbar", "план 1912 г.")])


def fig_whatif():
    rows = B["whatif"]
    W, rowh, top, l, r = 760, 36, 22, 360, 30
    H = top + rowh * len(rows) + 30
    x0, x1 = 16, 28
    sx = lambda v: l + (W - l - r) * (v - x0) / (x1 - x0)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="День прибытия последнего эшелона при разных условиях">']
    for v in range(x0, x1 + 1, 2):
        s.append(f'<line x1="{sx(v):.1f}" y1="{top - 6}" x2="{sx(v):.1f}" y2="{H - 26}" class="grid"/>')
        s.append(f'<text x="{sx(v):.1f}" y="{H - 10}" class="tick" text-anchor="middle">М{v}</text>')
    for i, row in enumerate(rows):
        y = top + i * rowh + rowh / 2
        words, lines, cur = row["title"].replace("Как в 1914 г. (расчёт на всей сети)", "Основной расчёт").split(), [], ""
        for w in words:
            if len(cur) + len(w) > 52:
                lines.append(cur); cur = w
            else:
                cur = (cur + " " + w).strip()
        lines.append(cur)
        for j, ln in enumerate(lines[:2]):
            s.append(f'<text x="{l - 14}" y="{y + 4 + (j - (len(lines[:2]) - 1) / 2) * 13:.1f}" class="lab{" strong" if i == 0 else ""}" text-anchor="end">{esc(ln)}</text>')
        a, b = row["corps"]["XVI"]["last"], row["corps"]["XXIV"]["last"]
        s.append(f'<circle cx="{sx(a):.1f}" cy="{y - 6:.1f}" r="5.5" class="dot c1"><title>XVI корпус: М{a}</title></circle>')
        s.append(f'<rect x="{sx(b) - 5:.1f}" y="{y + 1:.1f}" width="10" height="10" class="dot c2"><title>XXIV корпус: М{b}</title></rect>')
        s.append(f'<text x="{sx(a) + 10:.1f}" y="{y - 2:.1f}" class="val">{a}</text>')
        s.append(f'<text x="{sx(b) + 10:.1f}" y="{y + 10:.1f}" class="val">{b}</text>')
    s.append("</svg>")
    return fig("".join(s), "День прибытия последнего эшелона XVI и XXIV корпусов при изменённых условиях (шаг В).",
               [("c1 round", "XVI корпус"), ("c2", "XXIV корпус")])


PNAMES = dict(speed=("Скорость поезда", "200 км/сут", "325 км/сут"), ech=("Число эшелонов", "−20%", "+30%"),
              cap=("Пропускная способность остальных линий", "−30%", "+30%"), cap_east=("Линии округа и восточные дороги", "−30%", "+30%"),
              kvo_shift=("Готовность частей округа", "на 1 сут. раньше", "на 3 сут. позже"),
              oth_shift=("Готовность остальных войск", "на 1 сут. раньше", "на 2 сут. позже"),
              unload=("Выгрузка у Люблина и Холма", "вдвое меньше", "вдвое больше"),
              bg=("Сибирские и туркестанские эшелоны", "убраны", ""), load=("Пункты посадки", "по районам квартирования", ""))


def fig_tornado():
    oat = {r["label"]: r["res"] for r in D.get("oat", []) if "res" in r}
    if not oat:
        return ""
    base = LAD["XVI"]["C"]["last"]
    rows = []
    for k, (title, lo_t, hi_t) in PNAMES.items():
        if k in ("bg", "load"):
            key = "bg=off" if k == "bg" else "load=quarters"
            rows.append((title, [(oat[key]["XVI"]["C"]["last"] - base, lo_t)]))
        else:
            rows.append((title, [(oat[f"{k}=lo"]["XVI"]["C"]["last"] - base, lo_t), (oat[f"{k}=hi"]["XVI"]["C"]["last"] - base, hi_t)]))
    rows.sort(key=lambda r: -(max(d for d, _ in r[1] + [(0, "")]) - min(d for d, _ in r[1] + [(0, "")])))
    W, rowh, top, l, r = 760, 34, 28, 260, 110
    H = top + rowh * len(rows) + 30
    lim = max(4, max(abs(d) for _, v in rows for d, _ in v) + 1)
    sx = lambda v: l + (W - l - r) * (v + lim) / (2 * lim)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Чувствительность срока XVI корпуса к параметрам">']
    for v in range(-lim, lim + 1):
        s.append(f'<line x1="{sx(v):.1f}" y1="{top - 6}" x2="{sx(v):.1f}" y2="{H - 26}" class="{"axis" if v == 0 else "grid"}"/>')
        s.append(f'<text x="{sx(v):.1f}" y="{H - 10}" class="tick" text-anchor="middle">{("+" if v > 0 else "−" if v < 0 else "")}{abs(v)}</text>')
    for i, (title, vals) in enumerate(rows):
        y = top + i * rowh
        s.append(f'<text x="{l - 12}" y="{y + rowh / 2 + 4:.1f}" class="lab" text-anchor="end">{esc(title)}</text>')
        for d, t in vals:
            if d == 0:
                continue
            x = min(sx(0), sx(d))
            s.append(f'<rect x="{x:.1f}" y="{y + 7}" width="{abs(sx(d) - sx(0)) - 1:.1f}" height="{rowh - 14}" rx="3" class="{"bneg" if d < 0 else "bpos"}"><title>{esc(title)}: {esc(t)} → {("+" if d > 0 else "−")}{abs(d)} сут.</title></rect>')
            tx = sx(d) + (6 if d > 0 else -6)
            s.append(f'<text x="{tx:.1f}" y="{y + rowh / 2 + 4:.1f}" class="dlab" text-anchor="{"start" if d > 0 else "end"}">{esc(t)}</text>')
        if all(d == 0 for d, _ in vals):
            s.append(f'<text x="{sx(0) + 8:.1f}" y="{y + rowh / 2 + 4:.1f}" class="dlab">не влияет</text>')
    s.append("</svg>")
    return fig("".join(s), f"Сдвиг дня прибытия последнего эшелона XVI корпуса относительно основного расчёта (М{base}), в сутках. "
               "Каждая величина берётся на нижней и на верхней границе пределов проверки, остальные — как в основном расчёте.",
               [("bneg", "раньше"), ("bpos", "позже")])


def fig_mc():
    mc = mc_runs()
    if not mc:
        return ""
    W, H, m = 760, 280, (40, 14, 50, 40)
    half = (W - 20) / 2
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Распределение дня прихода последнего эшелона">']
    for i, (u, ev) in enumerate((("XVI", 24), ("XXIV", 29))):
        lo, hi = 18, 40
        okv = [min(L_(r, u, "C"), 99) for r in mc if PLAN_OK(r)]
        badv = [min(L_(r, u, "C"), 99) for r in mc if not PLAN_OK(r)]
        cnt = {d: okv.count(d) for d in range(lo, hi + 1)}
        cntb = {d: badv.count(d) for d in range(lo, hi + 1)}
        over = sum(1 for v in okv + badv if v > hi)
        ymax = max(cnt[d] + cntb[d] for d in cnt) + 1
        step = max(1, ymax // 4)
        sx, sy, s0 = axes(half, H, m, lo, hi + 1, 0, ymax, range(lo + 1, hi + 1, 3), range(0, ymax + 1, step), lambda v: f"М{v}", lambda v: str(v))
        g = [f'<g transform="translate({i * (half + 20):.0f},0)">']
        g.append(f'<rect x="{sx(ev):.1f}" y="{m[2]}" width="{sx(ev + 1) - sx(ev):.1f}" height="{H - m[2] - m[3]}" class="event"/>')
        g.append(f'<text x="{sx(ev + 0.5):.1f}" y="{m[2] - 6}" class="evlab" text-anchor="middle">М{ev}</text>')
        g += s0
        for d, c in cnt.items():
            cb = cntb[d]
            if c:
                g.append(f'<rect x="{sx(d) + 1:.1f}" y="{sy(c):.1f}" width="{sx(d + 1) - sx(d) - 2:.1f}" height="{sy(0) - sy(c):.1f}" class="{"c1" if u == "XVI" else "c2"}"><title>М{d}: {c} вар., согласующихся с планом</title></rect>')
            if cb:
                g.append(f'<rect x="{sx(d) + 1:.1f}" y="{sy(c + cb):.1f}" width="{sx(d + 1) - sx(d) - 2:.1f}" height="{sy(c) - sy(c + cb) - 2:.1f}" class="plan"><title>М{d}: {cb} вар., не согласующихся с планом</title></rect>')
        g.append(f'<text x="{m[0] - 30}" y="16" class="ptitle">{u} корпус{f" (ещё {over} позже М{hi})" if over else ""}</text>')
        g.append("</g>")
        out += g
    out.append("</svg>")
    return fig("".join(out), f"День выгрузки последнего эшелона в {len(mc)} вариантах со случайно выбранными исходными данными (шаг В). "
               "По вертикали — число вариантов. Основной расчёт: XVI корпус — М%d, XXIV — М%d." % (LAD["XVI"]["C"]["last"], LAD["XXIV"]["C"]["last"]),
               [("c1", "XVI корпус"), ("c2", "XXIV корпус"), ("plan", "варианты, не согласующиеся с планом 1912 г.")])


def fig_windows():
    rows = B["lots"]
    W, rowh, top, l, r = 760, 26, 26, 190, 16
    H = top + rowh * len(rows) + 30
    x0, x1 = 10, 50
    sx = lambda v: l + (W - l - r) * (v - x0) / (x1 - x0)
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Плановые и расчётные сроки прибытия частей округа">']
    for v in range(x0, x1 + 1, 5):
        s.append(f'<line x1="{sx(v):.1f}" y1="{top - 6}" x2="{sx(v):.1f}" y2="{H - 26}" class="grid"/>')
        s.append(f'<text x="{sx(v):.1f}" y="{H - 10}" class="tick" text-anchor="middle">М{v}</text>')
    for i, row in enumerate(rows):
        y = top + i * rowh
        s.append(f'<text x="{l - 10}" y="{y + rowh / 2 + 4:.1f}" class="lab" text-anchor="end">{esc(row["name"])}</text>')
        if row["plan"]:
            a, b = row["plan"]
            s.append(f'<rect x="{sx(a):.1f}" y="{y + 4}" width="{sx(b + 1) - sx(a):.1f}" height="7" rx="2" class="plan"><title>{esc(row["name"])}, план: М{a}–М{b}</title></rect>')
        a, b = row["first"], row["last"]
        s.append(f'<rect x="{sx(a):.1f}" y="{y + 13}" width="{sx(b + 1) - sx(a):.1f}" height="7" rx="2" class="c1"><title>{esc(row["name"])}, расчёт: М{a}–М{b}</title></rect>')
    s.append("</svg>")
    return fig("".join(s), "Сроки прибытия частей Казанского округа: план 1912 г. (проект расписания № 19) и основной расчёт (шаг В). "
               "Полоса охватывает дни от первых до последних эшелонов.", [("plan", "план"), ("c1", "расчёт")])


FIGS = dict(map=fig_map, traj=fig_traj, cum=fig_cum, whatif=fig_whatif, tornado=fig_tornado, mc=fig_mc, windows=fig_windows)

CSS = """
:root{
  /* Документ в одну колонку: текст 65 знаков, рисунки шире текста. Нейтраль холодная (стальная), акцент — синий первой серии. */
  --bg:#f5f7f9;--surface:#ffffff;--fg:#182028;--muted:#5a6673;--line:#d7dde3;--accent:#1f5fae;--soft:#e9eff6;
  --s1:#2a78d6;--s2:#eb6834;--s3:#1baf7a;--s0:#7b8794;--neck:#182028;--event:#f3e3b8;--plan:#aeb8c2;--neg:#1baf7a;--pos:#eb6834;
  --serif:"Literata",Georgia,"Times New Roman",serif;--sans:"Golos Text",system-ui,-apple-system,"Segoe UI",sans-serif;
  --mono:"JetBrains Mono",ui-monospace,Menlo,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#12161a;--surface:#1a1f25;--fg:#e3e8ed;--muted:#98a4b0;--line:#2d343c;--accent:#7fb2ee;--soft:#1f2933;
  --s1:#3987e5;--s2:#d95926;--s3:#199e70;--s0:#8793a0;--neck:#e3e8ed;--event:#4a3f1e;--plan:#5b6672;--neg:#199e70;--pos:#d95926;color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#12161a;--surface:#1a1f25;--fg:#e3e8ed;--muted:#98a4b0;--line:#2d343c;--accent:#7fb2ee;--soft:#1f2933;
  --s1:#3987e5;--s2:#d95926;--s3:#199e70;--s0:#8793a0;--neck:#e3e8ed;--event:#4a3f1e;--plan:#5b6672;--neg:#199e70;--pos:#d95926;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:16.5px/1.62 var(--sans)}
main{max-width:50rem;margin:0 auto;padding-block:40px 80px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1,h2,h3{font-family:var(--serif);text-wrap:balance;line-height:1.25;font-weight:600}
h1{font-size:2rem;margin:0 0 .6rem}
h2{font-size:1.5rem;margin:3rem 0 .8rem;padding-top:1.1rem;border-top:1px solid var(--line)}
h3{font-size:1.15rem;margin:2rem 0 .5rem}
h1+p{color:var(--muted);font-size:.95rem}
p,li{max-width:65ch}
p{margin:.7rem 0}
ul,ol{padding-left:1.3rem;display:grid;gap:.45rem;margin:.7rem 0}
strong{font-weight:600}
code{font-family:var(--mono);font-size:.84em;overflow-wrap:anywhere}
.lead{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:1.1rem 1.3rem;margin:1rem 0 0}
.lead ol{padding-left:1.2rem}
.tw{overflow-x:auto;margin:1rem 0}
table{border-collapse:collapse;font-size:.9rem;min-width:100%}
th,td{text-align:left;vertical-align:top;padding:.5rem .7rem .5rem 0;border-bottom:1px solid var(--line)}
th{font-weight:600;color:var(--muted);font-size:.8rem}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
figure.chart{margin:1.4rem 0 1.6rem;background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:14px 14px 12px}
.svgwrap{overflow-x:auto}
figure.chart svg{width:100%;min-width:620px;height:auto;display:block}
figcaption{font-size:.84rem;color:var(--muted);margin-top:.6rem;max-width:70ch}
.legend{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:.84rem;color:var(--muted);margin-top:8px}
.sw{display:inline-block;width:14px;height:10px;border-radius:2px;margin-right:6px;vertical-align:0}
.sw.round{width:11px;height:11px;border-radius:50%}
.sw.c1,.sw.r1{background:var(--s1)}.sw.c2,.sw.r2{background:var(--s2)}.sw.c3{background:var(--s3)}.sw.c0{background:var(--s0)}
.sw.cneck{background:var(--neck);height:5px}.sw.lC{background:var(--s1);height:4px}.sw.lA{background:var(--s0);height:2px}
.sw.planbar,.sw.plan{background:var(--plan);height:6px}.sw.bneg{background:var(--neg)}.sw.bpos{background:var(--pos)}
svg text{font-family:var(--sans)}
.grid{stroke:var(--line);stroke-width:1}.axis{stroke:var(--muted);stroke-width:1}
.tick{fill:var(--muted);font-size:11.5px;font-variant-numeric:tabular-nums}.axlab{fill:var(--muted);font-size:11.5px}
.lab{fill:var(--fg);font-size:12.5px}.lab.strong{font-weight:600}.val{fill:var(--fg);font-size:11.5px;font-variant-numeric:tabular-nums}
.dlab{fill:var(--muted);font-size:11.5px}.ptitle{fill:var(--fg);font-size:13px;font-weight:600}
.evlab{fill:var(--fg);font-size:11.5px;font-weight:600}.event{fill:var(--event)}
.rail{stroke:var(--line);stroke-width:1.2}.route{fill:none;stroke-width:3;stroke-linejoin:round;stroke-linecap:round;opacity:.9}
.route.r1{stroke:var(--s1)}.route.r2{stroke:var(--s2)}.neck{stroke:var(--neck);stroke-width:6;stroke-linecap:round;opacity:.85}
.necklab{fill:var(--fg);font-size:11.5px;font-weight:600}
.city{fill:var(--muted);font-size:11.5px}.city.strong{fill:var(--fg);font-weight:600}
.town{fill:var(--muted)}.orig{fill:var(--surface);stroke:var(--fg);stroke-width:2}.dest{fill:var(--fg)}.mark{fill:var(--s2)}
.tl{fill:none;stroke-width:1.1;opacity:.75}.tl.c1{stroke:var(--s1)}.tl.c2{stroke:var(--s2)}.tl.c3{stroke:var(--s3)}.tl.c0{stroke:var(--s0)}
.ln{fill:none;stroke-linejoin:round}.ln.lC{stroke:var(--s1);stroke-width:2.5}.ln.lA{stroke:var(--s0);stroke-width:1.5}
.planbar{stroke:var(--plan);stroke-width:6;stroke-linecap:round}
rect.c1,circle.c1{fill:var(--s1)}rect.c2{fill:var(--s2)}.dot{stroke:var(--surface);stroke-width:2}
rect.plan{fill:var(--plan)}.bneg{fill:var(--neg)}.bpos{fill:var(--pos)}
a{color:var(--accent)}
"""


def build():
    md = open(os.path.join(ROOT, "docs", "kvo_1914.md"), encoding="utf-8").read()
    V = values()
    figs = {}

    def sub(mm):
        key = mm.group(1)
        if key.startswith("fig:"):
            figs[key] = FIGS[key[4:]]()
            return f"FIGURE_{key[4:]}_"
        if key not in V:
            if key.startswith("mc_"):
                return "…"
            raise KeyError(key)
        return str(V[key])
    md = re.sub(r"\{\{([^}]+)\}\}", sub, md)
    title, body = convert(md)
    for key, svg in figs.items():
        body = body.replace(f"<p>FIGURE_{key[4:]}_</p>", svg)
    # блок «Главное» — в рамку
    i = body.find("<h2>Главное</h2>")
    j = body.find("<h2", i + 5)
    body = body[:i] + '<h2>Главное</h2><div class="lead">' + body[i + len("<h2>Главное</h2>"):j] + "</div>" + body[j:]
    return body


def main(out, standalone=False):
    body = build()
    head = ('<title>Казанский округ, 1914</title>\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600&family=JetBrains+Mono:wght@400&family=Literata:opsz,wght@7..72,500;7..72,600&display=swap">\n'
            f"<style>{CSS}</style>\n")
    page = head + f"<main>\n{body}\n</main>\n"
    if standalone:
        page = ('<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                + head + "</head><body>" + f"<main>\n{body}\n</main></body></html>")
    open(out, "w", encoding="utf-8").write(page)
    print(out, len(page))


if __name__ == "__main__":
    main(sys.argv[1], standalone="--standalone" in sys.argv)
