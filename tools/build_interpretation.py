"""docs/interpretation_1914.md → HTML-страница (для публикации и для site/). Минимальный конвертер markdown."""
import html
import re
import sys

SRC = "docs/interpretation_1914.md"


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    t = re.sub(r'\[([^\[\]]+)\]\(((?:https://|[a-z_0-9]+\.html|#)[^\s"<>)]*)\)',
               r'<a href="\2">\1</a>', t)
    return t


def convert(md):
    lines = md.split("\n")
    out, i = [], 0
    title = ""
    while i < len(lines):
        l = lines[i]
        if not l.strip():
            i += 1
            continue
        m = re.match(r"(#{1,3}) (.*)", l)
        if m:
            lvl = len(m.group(1))
            txt = m.group(2)
            if lvl == 1:
                title = txt
                out.append(f"<h1>{inline(txt)}</h1>")
            else:
                sid = re.match(r"(\d+(?:\.\d+)?)\.", txt)
                ident = f' id="s{sid.group(1).replace(".", "-")}"' if sid else ""
                out.append(f"<h{lvl}{ident}>{inline(txt)}</h{lvl}>")
            if txt.startswith("4.5"):
                out.append("<!--CHART-->")
            i += 1
            continue
        if l.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            head, body = rows[0], [r for r in rows[1:] if not set("".join(r)) <= set("-: ")]
            num = lambda c: bool(re.fullmatch(r"[−\-+]?[\d ,.]+", c))
            h = "".join(f"<th>{inline(c)}</th>" for c in head)
            b = "".join("<tr>" + "".join(f'<td{" class=n" if num(c) else ""}>{inline(c)}</td>' for c in r) + "</tr>" for r in body)
            out.append(f'<div class="tw"><table><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table></div>')
            continue
        m = re.match(r"(\s*)(-|\d+\.) (.*)", l)
        if m:
            ordered = m.group(2) != "-"
            items = []
            while i < len(lines):
                mm = re.match(r"(\s*)(-|\d+\.) (.*)", lines[i])
                if mm and len(mm.group(1)) == len(m.group(1)):
                    items.append(mm.group(3))
                elif lines[i].startswith("  ") and lines[i].strip() and items:
                    items[-1] += " " + lines[i].strip()
                else:
                    break
                i += 1
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>")
            continue
        para = [l.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not re.match(r"(#|\||\s*-\s|\s*\d+\.\s)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append(f"<p>{inline(' '.join(para))}</p>")
    return title, "\n".join(out)


def chart(theme_tokens=True):
    # Разложение среднего дня прибытия: готовность + ход / вклад сети / наивная маршрутизация (docs/mobilization_*.json)
    import json
    R = json.load(open("docs/mobilization_results.json"))
    D = json.load(open("docs/mobilization_diagnostics.json"))
    pb, px, sb, sx10 = D["plan/base"], D["plan/lines_x10_unload_inf"], D["stress/base"], D["stress/lines_x10_unload_inf"]
    dec = next(r for r in R["human"]["rows"] if r["key"] == "decentral")["mean_main"]
    rows = [("План, все основные части", px["mean_main"], pb["mean_main"] - px["mean_main"], dec - pb["mean_main"]),
            ("План, полевые корпуса 4-й и 5-й армий", px["meanf45"], pb["meanf45"] - px["meanf45"], None),
            ("Готовность к М2–5, полевые корпуса", sx10["meanf45"], sb["meanf45"] - sx10["meanf45"], None)]
    W, L, R, top, bh, gap = 720, 250, 60, 34, 26, 22
    xmax = 20
    sx = lambda v: L + (W - L - R) * v / xmax
    H = top + len(rows) * (bh + gap) + 34
    s = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Средний день выгрузки при разных условиях перевозки">']
    for t in range(0, xmax + 1, 2):
        x = sx(t)
        s.append(f'<line x1="{x:.1f}" y1="{top - 8}" x2="{x:.1f}" y2="{H - 30}" class="grid"/>')
        s.append(f'<text x="{x:.1f}" y="{H - 12}" class="tick" text-anchor="middle">М{t}</text>' if t else
                 f'<text x="{x:.1f}" y="{H - 12}" class="tick" text-anchor="middle">0</text>')
    for k, (lab, base, net, naive) in enumerate(rows):
        y = top + k * (bh + gap)
        s.append(f'<text x="{L - 10}" y="{y + bh / 2 + 4:.1f}" class="lab" text-anchor="end">{lab}</text>')
        s.append(f'<rect x="{sx(0):.1f}" y="{y}" width="{sx(base) - sx(0):.1f}" height="{bh}" class="b0"/>')
        s.append(f'<rect x="{sx(base):.1f}" y="{y}" width="{sx(base + net) - sx(base):.1f}" height="{bh}" class="b1"/>')
        end = base + net
        if naive:
            s.append(f'<rect x="{sx(end):.1f}" y="{y}" width="{sx(end + naive) - sx(end):.1f}" height="{bh}" class="b2"/>')
            end += naive
        s.append(f'<text x="{sx(end) + 6:.1f}" y="{y + bh / 2 + 4:.1f}" class="val">{str(round(end, 1)).replace(".", ",")}</text>')
    s.append("</svg>")
    leg = ('<div class="legend"><span><i class="k0"></i>Сроки готовности к отправке и время в пути</span>'
           '<span><i class="k1"></i>Задержка из-за ограничений путей и выгрузки</span>'
           '<span><i class="k2"></i>Дополнительная задержка при выборе кратчайшего пути</span></div>')
    cap = ('<p class="cap">Серым показан средний день выгрузки, когда пропускная способность линий увеличена '
           'в десять раз, а выгрузка свободна. Два остальных цвета показывают, на сколько суток увеличивается этот срок.</p>')
    return f'<figure class="chart">{"".join(s)}{leg}{cap}</figure>'


CSS = """
:root{
  /* Документ одной колонкой; заголовки — книжная антиква, числа — моноширинные, акцент — сигнальный красный */
  --bg:#f7f8f9;--surface:#ffffff;--fg:#1d2329;--muted:#5b6672;--line:#d9dee3;--accent:#b3261e;--accent-soft:#f3dedc;
  --bar0:#9aa7b4;--bar1:#b3261e;--bar2:#e2a59f;
  --serif:"Literata",Georgia,"Times New Roman",serif;--sans:"Golos Text",system-ui,-apple-system,"Segoe UI",sans-serif;
  --mono:"JetBrains Mono",ui-monospace,Menlo,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){
  --bg:#14181c;--surface:#1b2026;--fg:#e4e8ec;--muted:#9aa5b0;--line:#2e353d;--accent:#ef7a70;--accent-soft:#3a2523;
  --bar0:#56626e;--bar1:#ef7a70;--bar2:#7d4a45;color-scheme:dark}}
:root[data-theme="dark"]{
  --bg:#14181c;--surface:#1b2026;--fg:#e4e8ec;--muted:#9aa5b0;--line:#2e353d;--accent:#ef7a70;--accent-soft:#3a2523;
  --bar0:#56626e;--bar1:#ef7a70;--bar2:#7d4a45;color-scheme:dark}
body{background:var(--bg);color:var(--fg);font:16px/1.6 var(--sans)}
main{max-width:46rem;margin:0 auto;padding-block:40px 80px;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
h1,h2,h3{font-family:var(--serif);text-wrap:balance;line-height:1.25}
h1{font-size:2rem;margin:0 0 .6rem;font-weight:600}
h2{font-size:1.45rem;margin:2.6rem 0 .8rem;padding-top:1rem;border-top:1px solid var(--line);font-weight:600}
h3{font-size:1.15rem;margin:1.8rem 0 .5rem;font-weight:600}
h1+p{color:var(--muted);font-size:.95rem}
p,li{max-width:65ch}
ul,ol{padding-left:1.3rem;display:grid;gap:.35rem}
strong{font-weight:600}
code{font-family:var(--mono);font-size:.85em;background:var(--surface);border:1px solid var(--line);border-radius:3px;padding:0 .25em;overflow-wrap:anywhere}
#s1,h2:first-of-type{}
h2:first-of-type + ol{background:var(--surface);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:4px;padding:1rem 1rem 1rem 2.4rem}
.tw{overflow-x:auto;margin:1rem 0}
table{border-collapse:collapse;font-size:.9rem;min-width:100%}
th,td{text-align:left;vertical-align:top;padding:.45rem .6rem;border-bottom:1px solid var(--line)}
th{font-weight:600;color:var(--muted);font-size:.78rem;letter-spacing:.03em;text-transform:uppercase}
td.n{font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
figure.chart{margin:1.2rem 0 1.4rem;background:var(--surface);border:1px solid var(--line);border-radius:4px;padding:12px}
figure.chart svg{width:100%;height:auto;display:block}
.grid{stroke:var(--line);stroke-width:1}
.tick{fill:var(--muted);font:11px var(--mono)}
.lab{fill:var(--fg);font:12.5px var(--sans)}
.val{fill:var(--fg);font:12px var(--mono)}
.b0{fill:var(--bar0)}.b1{fill:var(--bar1)}.b2{fill:var(--bar2)}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:.82rem;color:var(--muted);margin-top:6px}
.legend i{display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.k0{background:var(--bar0)}.k1{background:var(--bar1)}.k2{background:var(--bar2)}
.cap{font-size:.8rem;color:var(--muted);margin:.5rem 0 0}
a{color:var(--accent)}
"""


def main(out, standalone=False):
    title, body = convert(open(SRC, encoding="utf-8").read())
    body = body.replace("<!--CHART-->", "", 1)
    # диаграмма — сразу после таблицы раздела 4.5
    idx = body.find('id="s4-5"')
    if idx >= 0:
        t_end = body.find("</table></div>", idx) + len("</table></div>")
        body = body[:t_end] + chart() + body[t_end:]
    head = (f'<title>{html.escape(title)}</title>\n'
            '<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
            '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Golos+Text:wght@400;500;600&family=JetBrains+Mono:wght@400&family=Literata:opsz,wght@7..72,500;7..72,600&display=swap">\n'
            f"<style>{CSS}</style>\n")
    page = head + f"<main>\n{body}\n</main>\n"
    if standalone:
        page = '<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' + head + "</head><body>" + f"<main>\n{body}\n</main></body></html>"
    open(out, "w", encoding="utf-8").write(page)
    print(out, len(page))


if __name__ == "__main__":
    main(sys.argv[1], standalone="--standalone" in sys.argv)
