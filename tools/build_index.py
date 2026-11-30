"""Сборка индекса источников: постраничный текст, печатные номера страниц, оглавления, полнотекстовый поиск.

Вход:  sources/catalog.yaml, файлы historic_sources/, OCR в data/ocr/<id>/pNNNN.txt
Выход: sources/index/<id>.pages.tsv   — стр. файла → печатная метка, качество, флаги
       sources/index/<id>.toc.yaml    — оглавление (закладки PDF или разбор страниц «Оглавление/Содержание»)
       sources/index/README.md        — сводная таблица
       data/text/<id>.jsonl           — исходный текст по страницам (не правится)
       data/index.sqlite              — FTS5 по нормализованному тексту (производный)
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
from collections import Counter

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = os.path.join(ROOT, "sources", "catalog.yaml")
IDX = os.path.join(ROOT, "sources", "index")
TXT = os.path.join(ROOT, "data", "text")
DB = os.path.join(ROOT, "data", "index.sqlite")


# ------------------------------------------------------------------ извлечение текста
def pages_pdf(path):
    out = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True).stdout
    pages = out.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def pages_djvu(path):
    n = int(subprocess.run(["djvused", path, "-e", "n"], capture_output=True, text=True).stdout.strip())
    return [subprocess.run(["djvutxt", f"--page={i}", path], capture_output=True, text=True).stdout for i in range(1, n + 1)]


def pages_ocr(src_id, path):
    n = int(subprocess.run(["djvused", path, "-e", "n"], capture_output=True, text=True).stdout.strip())
    d = os.path.join(ROOT, "data", "ocr", src_id)
    res = []
    for i in range(1, n + 1):
        f = os.path.join(d, f"p{i:04d}.txt")
        res.append(open(f, encoding="utf-8").read() if os.path.exists(f) else "")
    return res


def pages_doc(path):
    out = subprocess.run(["textutil", "-convert", "txt", "-stdout", path], capture_output=True, text=True).stdout
    return [out]


# ------------------------------------------------------------------ нормализация (только для поиска)
PREREFORM = str.maketrans({"ѣ": "е", "Ѣ": "Е", "і": "и", "І": "И", "ї": "и", "ѳ": "ф", "Ѳ": "Ф", "ѵ": "и", "Ѵ": "И",
                           "ё": "е", "Ё": "Е", "­": ""})


def normalize(text):
    t = text.translate(PREREFORM)
    t = re.sub(r"(\w)[-‐­]\s*\n\s*(\w)", r"\1\2", t)          # переносы слов
    t = re.sub(r"ъ\b", "", t)                                  # конечный ъ
    t = re.sub(r"Ъ\b", "", t)
    t = re.sub(r"\s+", " ", t)
    return t.lower()


def quality(text):
    t = text.strip()
    cyr = len(re.findall(r"[А-Яа-яЁёѣіѢІ]", t))
    lat = len(re.findall(r"[A-Za-z]", t))
    dig = len(re.findall(r"\d", t))
    words = re.findall(r"[А-Яа-яЁёѣі]+", t)
    good = sum(1 for w in words if 3 <= len(w) <= 18 and (w.islower() or w[1:].islower()))
    return dict(chars=len(t), cyr=cyr, lat=lat, dig=dig, wordlike=round(good / max(len(words), 1), 2))


def flags(text, q):
    f = []
    if q["chars"] < 40:
        f.append("empty")
    elif q["dig"] > 0.25 * max(q["chars"], 1) or len(re.findall(r"\.{5,}|\s{6,}\d", text)) > 15:
        f.append("table")
    if q["chars"] >= 40 and q["wordlike"] < 0.55 and "table" not in f:
        f.append("noisy")
    if re.search(r"(?i)\b(оглавлен|содержани)", text[:400]):
        f.append("toc")
    return f


# ------------------------------------------------------------------ печатные номера страниц
NUM = re.compile(r"(?<![\d.,])(\d{1,4})(?![\d.,%])")


def page_number_candidates(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    cand = set()
    zone = lines[:3] + lines[-3:]
    for l in zone:
        s = re.sub(r"[—–\-•■*]", " ", l)
        # номер — короткая строка или начало/конец колонтитула
        toks = s.split()
        if not toks:
            continue
        for tok in (toks[0], toks[-1]):
            m = NUM.fullmatch(tok.strip(".,"))
            if m:
                v = int(m.group(1))
                if 1 <= v <= 1500:
                    cand.add(v)
    return cand


def assign_printed(pages, window=12):
    """Подбираем printed = a*n + b по скользящему окну голосов; a = 1 (страницы) или 2 (развороты)."""
    n = len(pages)
    cands = [page_number_candidates(t) for t in pages]
    best = None
    for a in (1, 2):
        votes = []
        for i, cs in enumerate(cands, start=1):
            votes.append({c - a * i for c in cs} | ({c - 1 - a * i for c in cs} if a == 2 else set()))
        hits = 0
        res = []
        for i in range(n):
            lo, hi = max(0, i - window), min(n, i + window + 1)
            cnt = Counter(b for j in range(lo, hi) for b in votes[j])
            if cnt:
                b, k = cnt.most_common(1)[0]
                if k >= 3:
                    res.append((b, "detected" if b in votes[i] else "inferred"))
                    hits += k
                    continue
            res.append((None, None))
        if best is None or hits > best[0]:
            best = (hits, a, res)
    _, a, res = best
    out = []
    for i, (b, how) in enumerate(res, start=1):
        if b is None or a * i + b < 1:
            out.append(("", ""))
        elif a == 1:
            out.append((str(i + b), how))
        else:
            out.append((f"{2 * i + b}–{2 * i + b + 1}", how))
    return out, a


# ------------------------------------------------------------------ оглавление
TOC_LINE = re.compile(r"^(?P<title>.{3,}?)[\s.…·•,_-]{2,}(?P<p>\d{1,4})(?:\s*[—–-]\s*\d{1,4})?\s*$")


def toc_from_outline(path):
    try:
        from pypdf import PdfReader
        r = PdfReader(path)
        res = []

        def walk(items, level):
            for it in items:
                if isinstance(it, list):
                    walk(it, level + 1)
                else:
                    try:
                        res.append(dict(level=level, title=str(it.title).strip(), file_page=r.get_destination_page_number(it) + 1))
                    except Exception:
                        pass
        walk(r.outline, 0)
        return res
    except Exception:
        return []


def toc_from_pages(pages, printed):
    """Ищем страницы с «Оглавление/Содержание» в начале или конце книги и разбираем строки «… 123»."""
    n = len(pages)
    zone = list(range(min(25, n))) + list(range(max(0, n - 25), n))
    toc_pages = [i for i in zone if re.search(r"(?i)(оглавлен|содержани)", pages[i])]
    entries = []
    rev = {}
    for i, (p, _) in enumerate(printed, start=1):
        if p and "–" not in p:
            rev.setdefault(int(p), i)
        elif p:
            a, b = p.split("–")
            rev.setdefault(int(a), i)
            rev.setdefault(int(b), i)
    for i in toc_pages:
        # оглавление может продолжаться на следующих страницах; пункт может занимать несколько строк
        buf = []
        for j in range(i, min(i + 4, n)):
            for line in pages[j].splitlines():
                l = line.strip()
                if not l or re.fullmatch(r"(?i)(стр\.?|оглавлен\w*\.?|содержани\w*\.?|\d+|[ivxlc]+)", l):
                    continue
                m = TOC_LINE.match(l)
                if m:
                    title = " ".join(buf + [m.group("title")])
                    title = re.sub(r"\s{2,}", " ", title).strip(" .")
                    buf = []
                    pp = int(m.group("p"))
                    if len(title) >= 4 and re.search(r"[А-Яа-яA-Za-z]{3}", title):
                        entries.append(dict(title=title[:300], printed_page=pp, file_page=rev.get(pp)))
                else:
                    buf.append(l)
                    buf = buf[-6:]
    # убрать повторы
    seen, uniq = set(), []
    for e in entries:
        k = (e["title"], e["printed_page"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return [p + 1 for p in toc_pages], uniq


# ------------------------------------------------------------------ сборка
def build(only=None):
    cat = yaml.safe_load(open(CAT, encoding="utf-8"))
    os.makedirs(IDX, exist_ok=True)
    os.makedirs(TXT, exist_ok=True)
    if os.path.exists(DB) and not only:
        os.remove(DB)
    con = sqlite3.connect(DB)
    con.execute("CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(src UNINDEXED, page UNINDEXED, printed UNINDEXED, body, tokenize='unicode61 remove_diacritics 2')")
    summary = []
    for s in cat:
        if only and s["id"] not in only:
            continue
        path = os.path.join(ROOT, s["file"])
        kind = s["text"]
        if kind == "pdf_text":
            pages = pages_pdf(path)
        elif kind == "djvu_text":
            pages = pages_djvu(path)
        elif kind == "ocr":
            pages = pages_ocr(s["id"], path)
        elif kind == "doc":
            pages = pages_doc(path)
        else:
            pages = []
        printed, step = assign_printed(pages) if len(pages) > 3 else ([("", "")] * len(pages), 1)
        con.execute("DELETE FROM pages WHERE src = ?", (s["id"],))
        rows = []
        with open(os.path.join(TXT, f"{s['id']}.jsonl"), "w", encoding="utf-8") as fj:
            for i, t in enumerate(pages, start=1):
                q = quality(t)
                fl = flags(t, q)
                pr, how = printed[i - 1]
                rows.append((i, pr, how, q, fl))
                fj.write(json.dumps(dict(page=i, printed=pr, text=t), ensure_ascii=False) + "\n")
                if q["chars"] >= 40:
                    con.execute("INSERT INTO pages VALUES (?,?,?,?)", (s["id"], i, pr, normalize(t)))
        with open(os.path.join(IDX, f"{s['id']}.pages.tsv"), "w", encoding="utf-8") as f:
            f.write("file_page\tprinted\tprinted_how\tchars\tcyr\twordlike\tflags\n")
            for i, pr, how, q, fl in rows:
                f.write(f"{i}\t{pr}\t{how}\t{q['chars']}\t{q['cyr']}\t{q['wordlike']}\t{','.join(fl)}\n")
        toc = toc_from_outline(path) if path.endswith(".pdf") else []
        toc_pages, parsed = toc_from_pages(pages, printed)
        with open(os.path.join(IDX, f"{s['id']}.toc.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(dict(source=s["id"], outline=toc, toc_pages=toc_pages, parsed=parsed),
                           f, allow_unicode=True, sort_keys=False, width=200)
        n = len(rows)
        st = Counter(fl for r in rows for fl in r[4])
        det = sum(1 for r in rows if r[2] == "detected")
        inf = sum(1 for r in rows if r[2] == "inferred")
        summary.append(dict(id=s["id"], pages=n, empty=st["empty"], table=st["table"], noisy=st["noisy"],
                            printed=f"{det}+{inf}", step=step, outline=len(toc), toc_parsed=len(parsed),
                            text=kind, orth=s.get("orthography", "")))
        print(f"{s['id']:20s} pages={n:4d} empty={st['empty']:3d} table={st['table']:3d} noisy={st['noisy']:3d} "
              f"printed={det}+{inf} step={step} outline={len(toc)} toc={len(parsed)}", file=sys.stderr)
    con.commit()
    con.close()
    if not only:
        write_readme(cat, summary)


def write_readme(cat, summary):
    by = {s["id"]: s for s in cat}
    lines = ["# Индекс источников (генерируется tools/build_index.py — не править вручную)", "",
             "Поиск: `.venv/bin/python tools/src.py search \"пропускн* батрак*\"`; страница: `tools/src.py show <id> <стр. файла>`; ссылка: `tools/src.py cite <id> <стр. файла>`.", "",
             "| id | источник | стр. | текст | пустые | таблицы | шум | печ. номера (найдено+выведено) | оглавл. |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in summary:
        s = by[r["id"]]
        who = (s.get("authors") or s.get("editors") or [{"family": ""}])[0]["family"]
        lines.append(f"| `{r['id']}` | {who}. {s['title'][:70]} ({s.get('year', '?')}) | {r['pages']} | {r['text']}"
                     f"{', дореф.' if r['orth'] == 'prereform' else ''} | {r['empty']} | {r['table']} | {r['noisy']} | "
                     f"{r['printed']}{' (развороты)' if r['step'] == 2 else ''} | {r['outline'] or r['toc_parsed']} |")
    lines += ["", "Флаги страниц: `empty` — нет текста (картинка/пустая), `table` — таблица (цифры брать со скана), "
              "`noisy` — шумный OCR, `toc` — страница оглавления. «Выведено» — печатный номер не распознан на странице, а восстановлен по соседним."]
    open(os.path.join(IDX, "README.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    build(sys.argv[1:] or None)
