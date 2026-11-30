"""Собрать отчёт о трёх железнодорожных срезах."""

from html import escape
import json
from pathlib import Path
import re

from build_interpretation import CSS, convert

ROOT = Path(__file__).resolve().parents[1]


def num(value, digits=0):
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",")


def table(header, rows):
    return "\n".join("| " + " | ".join(row) + " |" for row in [header, ["---"] * len(header), *rows])


def queue_chart(data):
    cases = (
        ("smooth", "Равномерный подвоз", "var(--muted)", "3 5"),
        ("pulse", "Много хлеба в первую неделю", "var(--bar0)", ""),
        ("less_traction", "Нехватка паровозов или закрытие пути", "var(--accent)", ""),
        ("track_bypass", "Запасной путь при закрытии", "var(--fg)", "6 4"),
    )
    x = lambda d: 48 + (d - 1) * 28
    y = lambda q: 205 - q * 23
    svg = ['<svg viewBox="0 0 630 236" role="img" aria-label="Остаток хлеба в ожидании отправки по дням">']
    for q in (0, 2, 4, 6, 8):
        svg.append(f'<line class="grid" x1="48" y1="{y(q)}" x2="608" y2="{y(q)}"/>'
                   f'<text class="tick" x="40" y="{y(q)+4}" text-anchor="end">{q}</text>')
    for d in (1, 7, 14, 21):
        svg.append(f'<line class="grid" x1="{x(d)}" y1="21" x2="{x(d)}" y2="205"/>'
                   f'<text class="tick" x="{x(d)}" y="224" text-anchor="middle">{d}-й день</text>')
    legend = []
    for key, label, color, dash in cases:
        points = " ".join(f"{x(d):.1f},{y(value):.1f}" for d, value in enumerate(data[key]["waiting"], 1))
        svg.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.4" '
                   f'stroke-dasharray="{dash}"><title>{label}</title></polyline>')
        legend.append(f'<span><i style="background:{color}"></i>{label}</span>')
    svg.append("</svg>")
    return '<figure class="chart">' + "".join(svg) + '<figcaption class="legend">' + "".join(legend) + "</figcaption></figure>"


def report_values(data):
    baseline = {year: next(row for row in runs if row["capacity_scale"] == row["stock_scale"] == 1)
                for year, runs in data["limits"].items()}
    global_rows = [
        [year] + [num(row[k]) for k in ("need", "no_grain", "unavailable", "lines", "delivered")]
        for year, row in baseline.items()
    ]
    western_rows = []
    for key, label in (("base", "Существующие линии"), ("tula", "Новая Тула — Барановичи"),
                       ("pinsk", "Новая Пинск — Ковель"), ("both", "Обе новые линии")):
        normal = data["western"][f"{key}_normal"]["through"]
        failed = data["western"][f"{key}_brest"]["through"]
        western_rows.append([label, num(normal["km"]), num(normal["capacity"]), num(failed["capacity"])])
    relief = data["relief"]
    relief_rows = []
    cases = relief["cases"]
    for i, scale in enumerate(relief["stock_scales"]):
        relief_rows.append([num(scale * relief["offer"])] + [num(cases[key]["delivery"][i])
                           for key in ("base", "more_trains", "kazan_route")])
    east = data["eastern"]
    return {
        "global_table": table(["Год", "Потребность в зерне", "Нехватка запасов", "Нехватка из-за закрытых стыков",
                               "Нехватка из-за пропускной способности", "Доставка по расчёту"], global_rows),
        "west_table": table(["Вариант", "Тула — Ковель, км", "Предел, ваг./сут.",
                             "Предел при закрытии Брест — Ковель, ваг./сут."], western_rows),
        "relief_table": table(["Зерно к отправке, ваг./сут.", "Доставка в основном варианте",
                               "Доставка при увеличении пропускной способности на 50%",
                               "Доставка с линией Казань — Екатеринбург"], relief_rows),
        "closed_delivery": num(baseline["1919"]["delivered"]),
        "open_delivery": num(data["open_front"]["delivered"]),
        "historical_mileage": num(100 * 61067 / 207787),
        "arzamas_km": num(east["moscow_kazan"]["without_new"]["km"] - east["moscow_kazan"]["both"]["km"]),
        "via_simbirsk": num(east["volga"]["without_syzran"]["km"]),
        "via_north": num(east["volga"]["without_both"]["km"]),
        "pulse_peak": num(data["queue"]["pulse"]["peak"], 1),
        "traction_peak": num(data["queue"]["less_traction"]["peak"], 1),
        "queue_chart": "RAIL_QUEUE_FIGURE",
    }


def main():
    data = json.loads((ROOT / "docs/rail_experiments.json").read_text())
    vals = report_values(data)
    md = (ROOT / "docs/summary.md").read_text()
    title, body = convert(re.sub(r"\{\{(\w+)\}\}", lambda match: vals[match[1]], md))
    body = body.replace("<p>RAIL_QUEUE_FIGURE</p>", queue_chart(data["queue"]))
    assert "{{" not in body and "RAIL_QUEUE_FIGURE" not in body
    output = ROOT / "site/rail_experiments.html"
    output.write_text(
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{escape(title)}</title><style>{CSS}</style></head><body><main>'
        '<a href="index.html">К картам 1914, 1919 и 1921 годов</a>'
        f'{body}</main></body></html>\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
