"""site/sources.html — каталог источников, состояние текста, оглавления, карточки свидетельств (для историка)."""
import glob
import html
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src import cite  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
E = html.escape


def pages_stats(sid):
    p = os.path.join(ROOT, "sources", "index", f"{sid}.pages.tsv")
    if not os.path.exists(p):
        return None
    rows = [l.rstrip("\n").split("\t") for l in open(p, encoding="utf-8")][1:]
    n = len(rows)
    fl = lambda f: sum(1 for r in rows if f in r[6].split(","))
    pr = sum(1 for r in rows if r[1])
    return dict(n=n, empty=fl("empty"), table=fl("table"), noisy=fl("noisy"), printed=pr)


def toc(sid):
    p = os.path.join(ROOT, "sources", "index", f"{sid}.toc.yaml")
    if not os.path.exists(p):
        return []
    t = yaml.safe_load(open(p, encoding="utf-8"))
    if t["outline"]:
        return [("  " * e["level"] + e["title"], e["file_page"], None) for e in t["outline"]]
    return [(e["title"], e["file_page"], e["printed_page"]) for e in t["parsed"]]


def main():
    cat = yaml.safe_load(open(os.path.join(ROOT, "sources", "catalog.yaml"), encoding="utf-8"))
    cards = []
    for f in sorted(glob.glob(os.path.join(ROOT, "sources", "evidence", "*.yaml"))):
        cards.extend(yaml.safe_load(open(f, encoding="utf-8")) or [])
    by_src = {}
    for c in cards:
        by_src.setdefault(c["src"], []).append(c)
    out = ["""<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Источники и свидетельства</title><link rel="stylesheet" href="assets/style.css">
<style>.card{background:var(--surface-2);border-radius:6px;padding:8px 11px;margin:8px 0}.card q{color:var(--text-primary)}
.kind{display:inline-block;font-size:11px;padding:0 6px;border-radius:9px;border:1px solid var(--line);color:var(--text-secondary);margin-right:6px}
.toc{font-size:12px;color:var(--text-secondary);columns:2}.cite{font-size:12.5px;color:var(--text-secondary)}
input#q{width:100%;max-width:520px;padding:6px 8px;background:var(--surface-2);border:1px solid var(--line);color:var(--text-primary);border-radius:5px}</style>
</head><body><header class="top"><h1>Источники и свидетельства</h1><nav><a href="index.html">Обзор</a><a href="1914.html">1914</a><a href="1919.html">1919</a><a href="1921.html">1921</a><a href="mobilization.html">Мобилизация 1914</a><a href="sources.html" class="on">Источники</a></nav></header><div class="page">
<p>Здесь собраны описания изданий, оглавления и цитаты из исторических документов. Для цитаты указаны страница файла
и печатная страница, если её удалось установить. Цитаты сверены с распознанным текстом, его написание сохранено.
Сверка со сканом отмечена отдельно.</p>
<p class="small">В отчётах результаты расчёта описаны в настоящем времени, события и сведения из источников в прошедшем.
Допущения названы отдельно. <a href="kvo_1914.html#s0">Обозначения</a></p>
<p><input id="q" aria-label="Поиск по цитатам" placeholder="Поиск по цитатам" oninput="flt(this.value)"></p>
<h2>Каталог</h2><table class="t"><thead><tr><th>Код источника</th><th>Библиографическая ссылка</th><th>Страниц</th><th>Без текста</th><th>С таблицами</th><th>Плохо распознаны</th><th>С печатным номером</th><th>Цитат</th></tr></thead><tbody>"""]
    kinds = {"fact": "Свидетельство", "plan": "План", "estimate": "Оценка", "norm": "Норма", "counterfactual": "Проект"}
    for s in cat:
        st = pages_stats(s["id"]) or {}
        out.append(f"<tr><td><a href='#{s['id']}'><code>{s['id']}</code></a></td><td class='cite'>{E(cite(s['id']))}</td><td>{st.get('n','')}</td>"
                   f"<td>{st.get('empty','')}</td><td>{st.get('table','')}</td><td>{st.get('noisy','')}</td><td>{st.get('printed','')}</td>"
                   f"<td>{len(by_src.get(s['id'], []))}</td></tr>")
    out.append("</tbody></table>")
    for s in cat:
        out.append(f"<h2 id='{s['id']}'>{E(s['title'])}</h2><p class='cite'>{E(cite(s['id']))}</p>")
        if s.get("notes"):
            out.append(f"<p class='small'>{E(str(s['notes']))}</p>")
        t = toc(s["id"])
        if t:
            out.append("<details><summary>Оглавление (автоматически; номера страниц OCR могут быть искажены)</summary><div class='toc'>" +
                       "<br>".join(f"{E(a)} — стр. файла {b}" + (f", с. {c}" if c else "") for a, b, c in t[:120]) + "</div></details>")
        for c in sorted(by_src.get(s["id"], []), key=lambda c: c["file_page"]):
            vals = "; ".join(f"{E(str(v.get('applies_to','')))}: <b>{E(str(v.get('value')))}</b> {E(str(v.get('unit','')))}" for v in (c.get("values") or []))
            ch = c.get("checks") or {}
            status = " · " + ("Сверено со сканом" if ch.get("scan") else "Сверка со сканом не отмечена")
            if ch.get("historian"):
                status += " · Проверено историком"
            page_ref = f"стр. файла {c['file_page']}"
            if c.get("printed"):
                page_ref += f", печатная с. {c['printed']}"
            out.append(f"<div class='card' data-t='{E((c['id']+' '+c['claim']+' '+c['quote']).lower())}'><span class='kind'>{E(kinds[c['kind']])}</span>"
                       f"<code>{E(c['id'])}</code> · {E(page_ref)}{status}"
                       f"<br><q>{E(c['quote'])}</q><br>{E(c['claim'])}" + (f"<br><span class='small'>{vals}</span>" if vals else "") +
                       (f"<br><span class='small'>Архивная ссылка источника (цит. по): {E(str(c['secondary']))}</span>" if c.get("secondary") else "") +
                       (f"<br><span class='small'>⚠ {E(str(c['uncertainty']))}</span>" if c.get("uncertainty") else "") +
                       f"<br><span class='cite'>{E(cite(s['id'], c['file_page'], str(c.get('printed') or '')))}</span></div>")
    out.append("""</div><script>function flt(q){q=q.toLowerCase();document.querySelectorAll('.card').forEach(c=>{c.style.display=!q||c.dataset.t.includes(q)?'':'none'})}</script></body></html>""")
    open(os.path.join(ROOT, "site", "sources.html"), "w", encoding="utf-8").write("\n".join(out))
    print(f"sources.html: {len(cat)} источников, {len(cards)} карточек")


if __name__ == "__main__":
    main()
