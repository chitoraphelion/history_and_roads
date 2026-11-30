# Железные дороги России, 1914–1921

[Сайт](https://chitoraphelion.github.io/history_and_roads/) · [Каталог источников](sources/catalog.yaml)

Модели грузовых перевозок, мобилизации и демобилизации.

## Сборка сайта

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python model/build_site.py
python model/mob/build_mob_page.py
python tools/build_interpretation.py site/interpretation_1914.html --standalone
python tools/build_kvo_report.py site/kvo_1914.html --standalone
python tools/build_demob_report.py
python tools/build_rail_experiments.py
python tools/build_sources_page.py
python tools/build_historian_site.py
```

Подложка карт — [Historical Basemaps](https://github.com/aourednik/historical-basemaps), [GPL-3.0](data/raw/COPYING). Границы и подписи изменены.
