"""Спрос: сколько людей, с какого фронта, в какую губернию и когда их отпускают.

Календарь — новый стиль. День 0 = 1 ноября 1917 г. н. ст. (19 октября ст. ст.).
До 1 (14) февраля 1918 г. даты в источниках — по старому стилю (+13 дней), после — по новому.
"""
import datetime as dt

import numpy as np

import places as P

DAY0 = dt.date(1917, 11, 1)


def day(y, m, d, old_style=False):
    x = dt.date(y, m, d) + (dt.timedelta(days=13) if old_style else dt.timedelta(0))
    return (x - DAY0).days


def date_of(t):
    x = DAY0 + dt.timedelta(days=int(t))
    return x


def ru_date(t):
    """День расчёта → «10 (23) января 1918 г.» (старый стиль в скобках не даём после 14 февраля 1918 г.)."""
    months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
              "ноября", "декабря"]
    n = date_of(t)
    if n < dt.date(1918, 2, 14):
        o = n - dt.timedelta(days=13)
        if o.month == n.month:
            return f"{o.day} ({n.day}) {months[n.month - 1]}"
        return f"{o.day} {months[o.month - 1]} ({n.day} {months[n.month - 1]})"
    return f"{n.day} {months[n.month - 1]}"


def home_shares(table40, exclude=()):
    """Доли губерний среди призванных (таблица 40 ЦСУ) → {узел: доля}, {узел: губерния-метка}."""
    tot = sum(v for g, v in table40.items() if g not in exclude and P.NODE.get(g))
    shares, label = {}, {}
    for g, v in table40.items():
        n = P.NODE.get(g)
        if not n or g in exclude:
            continue
        parts = n if isinstance(n, tuple) else (n,)
        for x in parts:
            shares[x] = shares.get(x, 0.0) + v / tot / len(parts)
            label.setdefault(x, []).append(g)
    return shares, label


def group_of(node, label):
    gs = label.get(node, [])
    if any(g in P.KVO_EAST for g in gs):
        return "КВО за Волгой"
    if any(g in P.KVO for g in gs):
        return "КВО на правом берегу"
    return "остальные губернии"


def schedule_release(order_days, shares, T, delay=6):
    """Плановый выпуск: доля людей shares[i] получает право уехать в день order_days[i] + delay.
    Возвращает накопленную долю уволенных по дням (0…1)."""
    r = np.zeros(T)
    for d, s in zip(order_days, shares):
        t = int(d + delay)
        if 0 <= t < T:
            r[t:] += s
        elif t < 0:
            r[:] += s
    return np.minimum(r / max(sum(shares), 1e-12), 1.0)
