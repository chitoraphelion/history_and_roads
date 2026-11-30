"""Поиск и цитирование по индексу источников.

  src.py search "пропускн* батрак*" [--src ushakov1928] [-n 20]   — FTS5 (нормализованная орфография; * — префикс)
  src.py show <id> <стр_файла> [--lines a-b]                      — исходный текст страницы (дословно)
  src.py cite <id> <стр_файла>                                    — ссылка по ГОСТ Р 7.0.5 (сокращённая) с печатной стр.
  src.py toc <id>                                                 — оглавление
  src.py list                                                     — каталог
"""
import argparse
import json
import os
import re
import sqlite3
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_index import normalize  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = {s["id"]: s for s in yaml.safe_load(open(os.path.join(ROOT, "sources", "catalog.yaml"), encoding="utf-8"))}


def page_rec(src, page):
    with open(os.path.join(ROOT, "data", "text", f"{src}.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["page"] == page:
                return r
    raise SystemExit(f"нет страницы {page} в {src}")


def names(people):
    return ", ".join(f"{p['family']} {p.get('given', '')}".strip() for p in people)


def cite(src, page=None, printed=None):
    s = CAT[src]
    head = ""
    if s.get("authors"):
        a = s["authors"][0]
        head = f"{a['family']} {a.get('given', '')}".strip() + " "
    title = s["title"]
    if s.get("volume"):
        title += f". Т. {s['volume']}"
    resp = f" / под ред. {names(s['editors'])}" if s.get("editors") and not s.get("authors") else ""
    if s["type"] == "article":
        out = f"{head}{title} // {s['container']}. {s['year']}. № {s['issue']}."
    else:
        pub = f"{s.get('place', 'Б. м.')}" + (f": {s['publisher']}" if s.get("publisher") else "") + f", {s.get('year', 'б. г.')}"
        out = f"{head}{title}{resp}. {pub}."
    if page is not None:
        pr = printed if printed else None
        out += f" С. {pr}." if pr else f" [стр. файла {page}; печатный номер не установлен]."
        out += f"  [файл: {os.path.basename(s['file'])}, стр. {page}]"
    if s.get("verify"):
        out += f"  ⚠ проверить: {', '.join(s['verify'])}"
    return out


def cmd_search(q, src=None, n=20):
    con = sqlite3.connect(os.path.join(ROOT, "data", "index.sqlite"))
    qn = normalize(q).strip()
    sql = "SELECT src, page, printed, bm25(pages) AS r FROM pages WHERE pages MATCH ?"
    args = [qn]
    if src:
        sql += " AND src = ?"
        args.append(src)
    sql += " ORDER BY r LIMIT ?"
    args.append(n)
    terms = [t.rstrip("*") for t in re.findall(r"[\w*]+", qn) if t.upper() not in ("AND", "OR", "NOT", "NEAR")]
    for s, p, pr, _ in con.execute(sql, args):
        raw = page_rec(s, p)["text"].splitlines()
        hit = next((i for i, l in enumerate(raw) if any(t in normalize(l) for t in terms)), 0)
        frag = " ".join(x.strip() for x in raw[max(0, hit - 1): hit + 2])
        frag = re.sub(r"\s{2,}", " ", frag)[:260]
        print(f"[{s} стр.файла {p} | печ. {pr or '?'}] {frag}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("search"); a.add_argument("q"); a.add_argument("--src"); a.add_argument("-n", type=int, default=20)
    b = sub.add_parser("show"); b.add_argument("src"); b.add_argument("page", type=int); b.add_argument("--lines")
    c = sub.add_parser("cite"); c.add_argument("src"); c.add_argument("page", type=int, nargs="?")
    d = sub.add_parser("toc"); d.add_argument("src")
    sub.add_parser("list")
    args = ap.parse_args()
    if args.cmd == "search":
        cmd_search(args.q, args.src, args.n)
    elif args.cmd == "show":
        r = page_rec(args.src, args.page)
        lines = r["text"].splitlines()
        if args.lines:
            x, y = map(int, args.lines.split("-"))
            lines = lines[x - 1:y]
        print(f"# {args.src}, стр. файла {args.page}, печатная {r['printed'] or '?'}")
        print("\n".join(lines))
    elif args.cmd == "cite":
        pr = page_rec(args.src, args.page)["printed"] if args.page else None
        print(cite(args.src, args.page, pr))
    elif args.cmd == "toc":
        t = yaml.safe_load(open(os.path.join(ROOT, "sources", "index", f"{args.src}.toc.yaml"), encoding="utf-8"))
        for e in t["outline"]:
            print(f"{'  ' * e['level']}{e['title']}  → стр. файла {e['file_page']}")
        if not t["outline"]:
            print(f"(закладок нет; страницы оглавления: {t['toc_pages']})")
            for e in t["parsed"]:
                print(f"  {e['title'][:90]}  … {e['printed_page']}  → стр. файла {e['file_page']}")
    elif args.cmd == "list":
        for k, s in CAT.items():
            print(f"{k:20s} {cite(k)}")


if __name__ == "__main__":
    main()
