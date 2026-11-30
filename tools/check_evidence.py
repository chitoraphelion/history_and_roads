"""Проверка карточек свидетельств (sources/evidence/*.yaml): цитата должна найтись на указанной странице файла.

Сравнение — по нормализованному тексту (орфография, регистр, пробелы, переносы); допускается OCR-шум:
ищется лучшее совпадение окна и выводится доля совпадения. Карточки с совпадением < 0.85 — в отчёт.

Схема карточки (поля):
  id:            уникальный, напр. ush-cap-syzran-vyazma
  src:           id из catalog.yaml
  file_page:     страница файла (1-based)        printed: печатная страница (как в источнике)
  quote:         дословный фрагмент (как в источнике, без исправлений)
  claim:         что из этого следует (интерпретация)
  values:        [{name, value, unit, applies_to, direction?, date?}]   — машиночитаемые величины
  kind:          plan | fact | norm | counterfactual | estimate
  plan_version:  напр. «моб. расп. № 19, вариант А (с изм. 1912)», если относится к плану
  secondary:     архивная ссылка, приводимая источником («цит. по»), дословно
  uncertainty:   свободный текст (диапазон, сомнения OCR, разночтения)
  checks:        {scan: false, historian: false, independent: []}
  added_by:      claude | codex | человек
"""
import difflib
import glob
import json
import os
import sys

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_index import normalize  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def page_text(src, page):
    with open(os.path.join(ROOT, "data", "text", f"{src}.jsonl"), encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["page"] == page:
                return r
    return None


def best_match(quote, text):
    q, t = normalize(quote), normalize(text)
    if q in t:
        return 1.0
    sm = difflib.SequenceMatcher(None, t, q, autojunk=False)
    blocks = sum(b.size for b in sm.get_matching_blocks())
    return blocks / max(len(q), 1)


def main():
    cards = []
    for f in sorted(glob.glob(os.path.join(ROOT, "sources", "evidence", "*.yaml"))):
        for c in yaml.safe_load(open(f, encoding="utf-8")) or []:
            c["_file"] = os.path.basename(f)
            cards.append(c)
    ids = set()
    bad = 0
    for c in cards:
        problems = []
        if c["id"] in ids:
            problems.append("повтор id")
        ids.add(c["id"])
        r = page_text(c["src"], c["file_page"])
        if r is None:
            problems.append("нет страницы")
            score = 0
        else:
            score = best_match(c["quote"], r["text"])
            if score < 0.85:
                # возможно, цитата переходит на следующую страницу
                r2 = page_text(c["src"], c["file_page"] + 1)
                if r2:
                    score = max(score, best_match(c["quote"], r["text"] + "\n" + r2["text"]))
            if score < 0.85:
                problems.append(f"цитата не найдена ({score:.2f})")
            if c.get("printed") and r["printed"] and str(c["printed"]) not in str(r["printed"]).split("–"):
                problems.append(f"печатная стр. {c['printed']} ≠ индекс {r['printed']}")
        mark = "OK " if not problems else "ERR"
        bad += bool(problems)
        print(f"{mark} {c['id']:38s} {c['src']}:{c['file_page']} ({c['_file']}) {'; '.join(problems)}")
    print(f"\n{len(cards)} карточек, с проблемами: {bad}")
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
