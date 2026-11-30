"""Встроить комплект для историка в локальную HTML-страницу с замечаниями."""

import json
from pathlib import Path

from build_historian_site import FOLDER, PAGES, ROOT

TITLES = {
    "index.html": "Главная",
    "kvo_1914.html": "Мобилизация Казанского округа",
    "mobilization.html": "Мобилизация. Карта и план № 19",
    "interpretation_1914.html": "Мобилизация. Общий разбор",
    "demob_1917_1918.html": "Демобилизация 1917–1918 годов",
    "rail_experiments.html": "Проверки и варианты расчёта на сети 1914–1921 годов",
    "1914.html": "Карта 1914 года",
    "1919.html": "Карта 1919 года",
    "1921.html": "Карта 1921 года",
    "sources.html": "Источники",
}

TEMPLATE = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Ревью материалов для историка</title>
<style>
:root{color-scheme:light dark;font:15px system-ui,sans-serif}
*{box-sizing:border-box}
body{margin:0;height:100vh;height:100dvh;display:flex;flex-direction:column;background:Canvas;color:CanvasText}
header{padding:.6rem .9rem;border-bottom:1px solid GrayText}
.toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:.55rem}
button,select,textarea{font:inherit}
button,select{padding:.32rem .58rem}
select{max-width:100%}
button{cursor:pointer}
button:disabled{cursor:default}
#status{display:block;min-height:1.3em;margin-top:.45rem;color:GrayText}
iframe{flex:1;width:100%;min-height:0;border:0}
dialog{max-width:min(660px,calc(100% - 2rem));width:100%;max-height:calc(100% - 2rem);overflow:auto;
  border:1px solid GrayText;border-radius:8px;padding:1rem 1.2rem}
dialog::backdrop{background:#0007}
h2{margin:0 0 .7rem;font-size:1.2rem}
blockquote{padding-left:.75rem;border-left:3px solid #6786a8;margin:.6rem 0;white-space:pre-wrap;overflow-wrap:anywhere}
#quote{max-height:34vh;overflow:auto}
textarea{width:100%;margin:.35rem 0 .8rem;min-height:6rem;padding:.5rem}
.actions{display:flex;justify-content:flex-end;gap:.5rem}
article+article{border-top:1px solid GrayText;padding-top:1rem}
article p{white-space:pre-wrap;overflow-wrap:anywhere}
</style>
</head>
<body>
<header>
  <div class="toolbar">
    <label for="page">Страница</label>
    <select id="page"></select>
    <button id="open-notes" type="button">Замечания (0)</button>
    <button id="download" type="button" disabled>Скачать замечания</button>
  </div>
  <small id="status" role="status">Выделите текст и нажмите «Комментировать» рядом с ним.</small>
</header>
<iframe id="preview" title="Материалы для историка" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"></iframe>

<dialog id="editor">
  <form id="comment-form">
    <h2>Замечание к фрагменту</h2>
    <blockquote id="quote"></blockquote>
    <label for="comment">Что исправить?</label>
    <textarea id="comment" required></textarea>
    <div class="actions">
      <button type="button" id="cancel">Отмена</button>
      <button type="submit">Сохранить</button>
    </div>
  </form>
</dialog>
<dialog id="notes">
  <h2>Замечания</h2>
  <div id="saved-comments"></div>
  <div class="actions"><button type="button" id="close-notes">Закрыть</button></div>
</dialog>

<script id="review-pages" type="application/json">{{PAGES}}</script>
<script>{{SCRIPT}}</script>
</body>
</html>
"""


def main():
    pages = {name: {"title": TITLES[name], "html": (FOLDER / name).read_text(encoding="utf-8")}
             for name in ("index.html", *PAGES)}
    payload = json.dumps(pages, ensure_ascii=False).replace("<", "\\u003c")
    script = Path(__file__).with_name("review_historian.js").read_text(encoding="utf-8")
    if "</script" in script.lower():
        raise ValueError("Подключаемый JavaScript содержит закрывающий тег script")
    output = ROOT / "review_historian.html"
    output.write_text(TEMPLATE.replace("{{SCRIPT}}", script).replace("{{PAGES}}", payload), encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
