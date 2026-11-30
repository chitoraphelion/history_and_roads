"""Собрать автономный HTML-отчёт по сохранённым результатам демобилизации."""

from datetime import date, timedelta
from html import escape
from pathlib import Path
import json
import re

import numpy as np

from build_interpretation import CSS, convert

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs/demob_results.json"
TEMPLATE = ROOT / "docs/demob_1917_1918.md"
OUTPUT = ROOT / "site/demob_1917_1918.html"
PROFILE_NAMES = {"orders": "По датам приказов", "early": "Более ранний подход"}
STEP_NAMES = {"A": "А. Без ожидания", "B": "Б. С учётом пропускной способности линий",
              "C": "В. С учётом линий и числа поездов для округа"}
CASE_NAMES = {
    "Посадка восточнее": "Посадка в Витебске, Орше и Гомеле",
    "Больше места для округа": "Для округа выделено больше поездов",
    "Больше места на линиях": "Линии пропускают больше поездов",
    "Малый спрос и высокие мощности": "Меньше пассажиров, больше поездов и мест",
    "Большой спрос и низкие мощности": "Больше пассажиров, меньше поездов и мест",
}


def number(value, decimals=1):
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def percent(value):
    return number(value * 100, 0) + "%"


def thousands(value):
    return number(value / 1000, 1)


def day_label(day0, day):
    if day is None:
        return "после конца расчёта"
    when = day0 + timedelta(days=day)
    months = ("января", "февраля", "марта", "апреля", "мая", "июня",
              "июля", "августа", "сентября", "октября", "ноября", "декабря")
    return f"{when.day} {months[when.month - 1]}"


def table(header, rows):
    return "\n".join("| " + " | ".join(row) + " |" for row in [header, ["---"] * len(header), *rows])


def arrival_chart(run, day0):
    start = (date(1917, 11, 23) - day0).days
    end = (date(1918, 5, 20) - day0).days
    x = lambda day: 48 + (day - start) / (end - start) * 584
    y = lambda fraction: 212 - fraction * 184
    title = PROFILE_NAMES[run["profile"]]
    parts = [f'<figure class="chart"><svg viewBox="0 0 652 242" role="img" aria-label="{title}. Доля людей, готовых к посадке или уже прибывших к каждой дате">']
    for fraction in (0, 0.25, 0.5, 0.75, 1):
        yy = y(fraction)
        parts.append(f'<line class="grid" x1="48" y1="{yy}" x2="632" y2="{yy}"/>'
                     f'<text class="tick" x="42" y="{yy+4}" text-anchor="end">{percent(fraction)}</text>')
    for month, label in enumerate(("дек.", "янв.", "фев.", "март", "апр.", "май")):
        when = date(1917, 12, 1) if month == 0 else date(1918, month, 1)
        xx = x((when - day0).days)
        parts.append(f'<line class="grid" x1="{xx:.1f}" y1="28" x2="{xx:.1f}" y2="212"/>'
                     f'<text class="tick" x="{xx:.1f}" y="229" text-anchor="middle">{label}</text>')
    parts.append(f'<text class="lab" x="48" y="17">{title}</text>')
    series = [
        (run["ready"], "var(--muted)", "2 4", "Готовы к посадке"),
        (np.cumsum(run["A"]["daily"]) / run["people"], "var(--fg)", "", "Доля прибывших без ожидания, вариант А"),
        (np.cumsum(run["C"]["daily"]) / run["people"], "var(--accent)", "5 3", "Доля прибывших с учётом ограничений, вариант В"),
    ]
    for data, color, dash, label in series:
        points = " ".join(f"{x(d):.2f},{y(min(data[d], 1)):.2f}" for d in range(start, end + 1))
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" '
                     f'stroke-dasharray="{dash}" vector-effect="non-scaling-stroke"><title>{label}</title></polyline>')
    legend = "".join(f'<span><i style="background:{color}"></i>{label}</span>' for _, color, _, label in series)
    parts.append(f'</svg><figcaption class="legend">{legend}</figcaption></figure>')
    return "\n".join(parts)


def values(data):
    day0 = date.fromisoformat(data["day0"])
    base = [r for r in data["runs"] if r["name"] == "Базовый"]
    orders, early = base
    base_rows = []
    for run in base:
        for step, name in STEP_NAMES.items():
            row = run[step]
            wait = number(row.get("waiting_days", 0))
            base_rows.append([PROFILE_NAMES[run["profile"]], name, percent(row["by"]["brest"]),
                              percent(row["by"]["april12"]), day_label(day0, row["p90"]), wait])

    range_rows = []
    case_rows = []
    ferry_rows = []
    waits = []
    for profile, title in PROFILE_NAMES.items():
        runs = [r for r in data["runs"] if r["profile"] == profile]
        sample = [r for r in runs if r["name"].startswith("Перебор")]
        boundaries = (100 * min(r["C"]["by"]["brest"] for r in sample),
                      100 * max(r["C"]["by"]["brest"] for r in sample))
        wait = [r["C"]["waiting_days"] for r in sample]
        lo, hi = number(min(wait)), number(max(wait))
        waits.extend(wait)
        range_rows.append([title, f"{number(boundaries[0], 0)}–{number(boundaries[1], 0)}%",
                           lo if lo == hi else f"{lo}–{hi}"])
        for r in runs:
            if r["name"] in CASE_NAMES:
                case_rows.append([title, CASE_NAMES[r["name"]], day_label(day0, r["C"]["p90"]),
                                  number(r["C"]["waiting_days"]), thousands(r["C"]["peak_queue"])])
            if r["name"] in {"Базовый", "Зимнее снижение на переправе", "Резкое ограничение переправы"}:
                ferry_rows.append([title, r["name"], day_label(day0, r["C"]["ferry_p90"]),
                                   day_label(day0, r["C"]["p90"])])

    high = next(r for r in data["runs"] if r["profile"] == "orders" and r["name"] == "Большой спрос и низкие мощности")
    more_trains = next(r for r in data["runs"] if r["profile"] == "orders" and r["name"] == "Больше места для округа")
    return {
        "front_stock": number(data["front_stock"], 0),
        "front_plan": str(data["front_plan"]),
        "share": number(100 * data["district_share"]),
        "people": thousands(orders["people"]),
        "budget": number(orders["departures_per_day"]),
        "orders_brest": percent(orders["C"]["by"]["brest"]),
        "early_brest": percent(early["C"]["by"]["brest"]),
        "orders_peak": thousands(orders["C"]["peak_queue"]),
        "high_wait_C": number(high["C"]["waiting_days"], 0),
        "more_trains_peak": thousands(more_trains["C"]["peak_queue"]),
        "max_sample_wait": number(max(waits)),
        "ferry_people": thousands(orders["ferry_people"]),
        "sample_size": str(data["sample_size_per_profile"]),
        "base_table": table(["Подход к станциям", "Вариант расчёта", "Расчётная доля к 3 марта", "Расчётная доля к 12 апреля",
                             "Дата прибытия 90% по расчёту", "Среднее ожидание, суток"], base_rows),
        "sample_table": table(["Подход к станциям", "Расчётная доля к 3 марта", "Среднее ожидание, суток"], range_rows),
        "cases_table": table(["Подход к станциям", "Условия расчёта", "Дата прибытия 90% по расчёту", "Среднее ожидание, суток",
                              "Наибольшее число ожидающих, тыс. чел."], case_rows),
        "ferry_table": table(["Подход к станциям", "Условия на переправе", "Расчётная дата прибытия 90% в две территории",
                              "Расчётная дата прибытия 90% в округ"], ferry_rows),
    }


def main():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    text = TEMPLATE.read_text(encoding="utf-8")
    val = values(data)
    text = re.sub(r"\{\{(\w+)\}\}", lambda m: val[m[1]], text)
    title, body = convert(text)
    day0 = date.fromisoformat(data["day0"])
    charts = "\n".join(arrival_chart(r, day0) for r in data["runs"] if r["name"] == "Базовый")
    body = body.replace("<p>GRAFIKI_DEMOB</p>", charts)
    if "{{" in body or "GRAFIKI_DEMOB" in body:
        raise ValueError("Остались незаполненные элементы отчёта")
    OUTPUT.write_text(
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>\n{body}\n</main></body></html>\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
