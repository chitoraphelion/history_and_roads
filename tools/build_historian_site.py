"""Собрать отдельный комплект HTML для передачи историку."""

from html.parser import HTMLParser
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from build_interpretation import CSS

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
FOLDER = ROOT / "site_for_historian"
ARCHIVE = FOLDER.with_suffix(".zip")
PAGES = (
    "kvo_1914.html",
    "mobilization.html",
    "interpretation_1914.html",
    "demob_1917_1918.html",
    "rail_experiments.html",
    "1914.html",
    "1919.html",
    "1921.html",
    "sources.html",
)
BACK = '<a href="index.html">К списку материалов</a>'

INDEX = """<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Железнодорожные перевозки России</title>
  <style>
  {{CSS}}
  .priority{list-style:none;padding:0;gap:.85rem}
  .priority li{max-width:none;background:var(--surface);border:1px solid var(--line);
      border-left:3px solid var(--accent);border-radius:6px;padding:1rem 1.2rem}
  .priority h3{margin:0 0 .3rem;font-size:1.25rem}
  .priority p{margin:.35rem 0}
  .related{display:flex;flex-wrap:wrap;gap:.3rem 1.15rem;font-size:.9rem}
  footer{margin-top:2.4rem;padding-top:1rem;border-top:1px solid var(--line)}
  </style>
</head>
<body>
<main>
  <h1>Железнодорожные перевозки России</h1>
  <p>В отчётах настоящее время относится к результатам расчёта, прошедшее к событиям и сведениям из источников. Допущения указаны отдельно. <a href="kvo_1914.html#s0">Обозначения</a></p>

  <section aria-labelledby="main-studies">
    <h2 id="main-studies">Основные отчёты</h2>
    <ul class="priority">
      <li>
        <h3><a href="kvo_1914.html">Мобилизация 1914 года</a></h3>
        <p>Сроки прибытия корпусов Казанского округа и их зависимость от готовности частей к отправке, расстояния и пропускной способности линий.</p>
        <p class="related"><a href="mobilization.html">Карта эшелонов и диаграмма по плану № 19</a> · <a href="interpretation_1914.html">Общий разбор расчёта</a></p>
      </li>
      <li>
        <h3><a href="demob_1917_1918.html">Демобилизация 1917–1918 годов</a></h3>
        <p>Возвращение с Западного фронта в Казанский округ. Как сроки подхода к станциям и число поездов влияли на ожидание.</p>
      </li>
    </ul>
  </section>

  <section aria-labelledby="examples">
    <h2 id="examples">Другие расчёты</h2>
    <ul>
      <li><a href="1914.html">1914 год</a> — довоенная сеть и вывоз зерна через порты.</li>
      <li><a href="1919.html">1919 год</a> — движение хлеба и угля через сеть, разделённую фронтами.</li>
      <li><a href="1921.html">1921 год</a> — доставка помощи в районы голода.</li>
      <li><a href="rail_experiments.html">Проверки и варианты расчёта</a> — новые линии, очереди, мосты и переправы.</li>
    </ul>
  </section>

  <footer>
    <p><a href="sources.html">Каталог источников и цитаты из документов</a> · <a href="https://github.com/chitoraphelion/history_and_roads">Код и данные</a></p>
    <p>Подложка карт — <a href="https://github.com/aourednik/historical-basemaps">Historical Basemaps</a>, <a href="https://github.com/aourednik/historical-basemaps/blob/master/LICENSE">GPL-3.0</a>. Границы и подписи изменены.</p>
  </footer>
</main>
</body>
</html>
"""


def offline_copy(name):
    html = (SITE / name).read_text(encoding="utf-8")

    def stylesheet(match):
        link, href = match[0], match[1]
        if urlsplit(href).hostname in {"fonts.googleapis.com", "fonts.gstatic.com"}:
            return ""
        if 'rel="stylesheet"' in link:
            css = (SITE / href).read_text(encoding="utf-8")
            return f"<style>\n{css}\n</style>"
        return link

    def script(match):
        code = (SITE / match[1]).read_text(encoding="utf-8")
        if re.search(r"</script", code, re.I):
            raise ValueError(f"В {match[1]} есть строка, завершающая HTML-тег script")
        return f"<script>\n{code}\n</script>"

    html = re.sub(r'<link\b[^>]*\bhref="([^"]+)"[^>]*>', stylesheet, html)
    html = re.sub(r'<script src="([^"]+)"></script>', script, html)
    if "<nav>" in html:
        return re.sub(r"<nav>.*?</nav>", f"<nav>{BACK}</nav>", html, count=1, flags=re.S)
    if '<a href="index.html">' in html:
        return re.sub(r'<a href="index.html">[^<]*</a>', BACK, html, count=1)
    return html.replace("<main>", f'<main>\n<p class="small">{BACK}</p>', 1)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.anchors.add(attrs["id"])
        if tag == "a" and attrs.get("href"):
            self.links.append(urlsplit(attrs["href"]))
        if attrs.get("src") or (tag == "link" and attrs.get("href")):
            raise ValueError(f"Подключённый файл должен быть встроен в HTML: {tag}, {attrs}")


def main():
    pages = {"index.html": INDEX.replace("{{CSS}}", CSS)}
    pages.update({name: offline_copy(name) for name in PAGES})
    parsed = {}
    for name, content in pages.items():
        parser = Links()
        parser.feed(content)
        parsed[name] = parser
    for name, parser in parsed.items():
        for link in parser.links:
            if link.scheme or link.netloc:
                continue
            target = link.path or name
            if target not in parsed or (link.fragment and link.fragment not in parsed[target].anchors):
                raise ValueError(f"Нерабочая ссылка в {name}: {link.geturl()}")

    FOLDER.mkdir(exist_ok=True)
    for name, content in pages.items():
        (FOLDER / name).write_text(content, encoding="utf-8")
    with TemporaryDirectory(prefix=".historian-", dir=ROOT) as work:
        draft = Path(work) / ARCHIVE.name
        with ZipFile(draft, "w", ZIP_DEFLATED, compresslevel=9) as archive:
            for name in pages:
                archive.write(FOLDER / name, f"{FOLDER.name}/{name}")
        with ZipFile(draft) as archive:
            if archive.testzip() is not None:
                raise ValueError("Архив не прошёл проверку")
        draft.replace(ARCHIVE)
    print(f"{ARCHIVE.name}: {len(pages)} файлов HTML")


if __name__ == "__main__":
    main()
