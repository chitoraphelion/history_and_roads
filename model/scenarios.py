"""Сценарии 1914 / 1919 / 1921: контроль узлов, связи между режимами, спрос, деградация.

Исторические основания и сценарные величины описаны в docs/summary.md.
Единицы спроса — Мт/год; в модели переводятся в гружёные вагоны/сутки (1 Мт/год ≈ 167 ваг./сут).
"""

# Старый ход через Рузаевку и новый через Арзамас сходятся у Шихран.
# Оба пользуются одним мостом. Ушаков, с. 38; СНК, 1918, ст. 654.
TRANSIT_NODES = {
    "arzamas": ("Арзамас", 55.39, 43.84, 0),
    "kanash": ("Шихраны / Канаш", 55.51, 47.49, 0),
}
REPLACED_CORRIDORS = {frozenset(("ruzaevka", "kazan"))}
ADDED_CORRIDORS = (
    ("ruzaevka", "kanash", "C", None),
    ("kanash", "kazan", "C", 1913),
    ("msk", "arzamas", "C", 1912),
    ("arzamas", "kanash", "C", 1919),
)
CORRIDOR_NOTES = {
    frozenset(("kanash", "kazan")): "Общий ход к мосту у Свияжска, открытому в 1913 г. (История ж/д транспорта, т. 1)",
    frozenset(("msk", "arzamas")): "Довоенный ход через Люберцы (Ушаков, с. 38–39)",
    frozenset(("arzamas", "kanash")): "Арзамас — Шихраны, ввод в 1919 г. (Чувашская энциклопедия)",
    frozenset(("simbirsk", "ufa")): "Сквозной ход через мост у Симбирска с 1916 г. (Президентская библиотека)",
}

# ---------------------------------------------------------------- режимы
REGIMES = {
    # код: (подпись, цвет заливки)
    "RI": ("Российская империя", "#c9b79c"),
    "KVZHD": ("КВЖД (полоса отчуждения в Китае)", "#d8c8a8"),
    "RED": ("РСФСР (советская власть)", "#d9534f"),
    "AFSR": ("ВСЮР (Деникин)", "#f0ad4e"),
    "KOLCHAK": ("Российское государство (Колчак), атаманы, интервенты", "#5b8db8"),
    "NORTH": ("Северная область (Миллер)", "#7aa6c2"),
    "NWA": ("Северо-Западная армия (Юденич)", "#8fb3d9"),
    "MAKHNO": ("Повстанцы Махно", "#333333"),
    "UNR": ("УНР (Петлюра)", "#e5d36b"),
    "POLAND": ("Польша", "#c57fbf"),
    "LITHUANIA": ("Литва", "#9fcf8f"),
    "LATVIA": ("Латвия", "#b6d7a8"),
    "BERMONDT": ("Западная добровольческая армия (Бермондт)", "#999999"),
    "ESTONIA": ("Эстония", "#a4c9a0"),
    "FINLAND": ("Финляндия", "#cfe2f3"),
    "ROMANIA": ("Румыния (Бессарабия)", "#d5a6bd"),
    "AZ": ("Азербайджанская Демократическая Республика", "#b4a7d6"),
    "GE": ("Грузинская Демократическая Республика", "#a2c4c9"),
    "AM": ("Республика Армения", "#ead1dc"),
    "BATUM": ("Батумская область (британская администрация)", "#9fb7c9"),
    "BUKHARA": ("Бухарский эмират", "#e6b8af"),
    "TRANSCASP": ("Закаспий (белые)", "#f6d7a7"),
    # 1921
    "RSFSR": ("РСФСР", "#d9534f"),
    "UKR": ("Украинская ССР", "#e06666"),
    "BSSR": ("Белорусская ССР", "#e88b8b"),
    "TRANSCAUC": ("Азербайджанская, Армянская, Грузинская ССР", "#cc6f6f"),
    "FER": ("Дальневосточная республика (буфер)", "#e69138"),
    "PRIAMUR": ("Временное Приамурское правительство (+ японские войска)", "#6fa8dc"),
    "BNSR": ("Бухарская Народная Советская Республика", "#ea9999"),
    "CHINA": ("КВЖД (китайская администрация)", "#d8c8a8"),
    "TURKEY": ("Турция (Карс)", "#cccccc"),
}

# ---------------------------------------------------------------- срезы
YEARS = {
    1914: dict(
        title="1914 — довоенный срез (первая половина 1914 г.)",
        date="первая половина 1914",
        cap_factor=1.0,
        prod_factor=1.0,
    ),
    1919: dict(
        title="1919 — срез на 18 октября 1919 г. (н. ст.)",
        date="18.10.1919",
        cap_factor=0.5,
        prod_factor=0.6,
    ),
    1921: dict(
        title="1921 — срез на 15 июля 1921 г. (н. ст.)",
        date="15.07.1921",
        cap_factor=0.35,
        prod_factor=0.5,
    ),
}

# Контроль узлов. 1914 — всё «RI», КВЖД отдельно (но связь полная).
CONTROL = {1914: {}, 1919: {}, 1921: {}}

def _assign(year, regime, ids):
    for i in ids.split():
        CONTROL[year][i] = regime

_assign(1914, "KVZHD", "manchuria harbin pogranichnaya")

# --- 18.10.1919 ---
_assign(1919, "AFSR", """orel kursk kharkov kupyansk lozovaya sinelnikovo poltava kremenchug kiev kazatin
    znamenka dolinskaya nikolaev odessa birzula bakhmach voronezh liski millerovo likhaya rostov taganrog
    mariupol yuzovka debaltsevo lugansk popasnaya valuyki tsaritsyn povorino tikhoretskaya ekaterinodar novorossiysk
    armavir minvody beslan grozny petrovsk derbent melitopol dzhankoy simferopol sevastopol ekaterinoslav""")
_assign(1919, "MAKHNO", "alexandrovsk")
_assign(1919, "UNR", "zhmerinka proskurov shepetovka")
_assign(1919, "POLAND", """warsaw lodz sosnowiec ivangorod lublin kovel brest belostok grodno vilna baranovichi
    luninets pinsk minsk molodechno bobruisk rovno""")
_assign(1919, "LITHUANIA", "kovno")
_assign(1919, "LATVIA", "riga libava vindava")
_assign(1919, "BERMONDT", "mitava")
_assign(1919, "ESTONIA", "reval dorpat valga narva")
_assign(1919, "NWA", "gatchina luga")
_assign(1919, "NORTH", "arkhangelsk obozerskaya medgora kem murmansk")
_assign(1919, "FINLAND", "vyborg helsingfors")
_assign(1919, "ROMANIA", "bender kishinev")
_assign(1919, "AZ", "baku ganja")
_assign(1919, "GE", "tiflis")
_assign(1919, "BATUM", "batum")  # британская оккупационная администрация до июля 1920
_assign(1919, "AM", "aleksandropol kars erivan")
_assign(1919, "RED", "kagan")  # Новая Бухара — русский ж/д посёлок, линия в руках советской власти
_assign(1919, "TRANSCASP", "krasnovodsk")
_assign(1919, "KOLCHAK", """petropavlovsk omsk novonikolaevsk barnaul semipalatinsk taiga tomsk krasnoyarsk irkutsk
    verkhneudinsk chita karymskaya kuenga rukhlovo alekseevsk blagoveshchensk obluchye khabarovsk nikolsk
    vladivostok""")
_assign(1919, "KVZHD", "manchuria harbin pogranichnaya")
# остальные узлы 1919 — RED (Москва, Петроград, Поволжье, Урал до Тобола, Туркестан через Актюбинск)

# --- 15.07.1921 ---
_assign(1921, "UKR", """kiev kazatin zhmerinka proskurov shepetovka birzula odessa znamenka dolinskaya nikolaev
    bakhmach poltava kremenchug kharkov kupyansk lozovaya sinelnikovo ekaterinoslav alexandrovsk melitopol
    yuzovka debaltsevo lugansk popasnaya mariupol""")
_assign(1921, "BSSR", "minsk bobruisk")  # Жлобин (Гомельская губ.) — РСФСР до 1924
_assign(1921, "TRANSCAUC", "baku ganja tiflis batum aleksandropol erivan")
_assign(1921, "TURKEY", "kars")
_assign(1921, "POLAND", """warsaw lodz sosnowiec ivangorod lublin kovel brest belostok grodno vilna baranovichi
    luninets pinsk molodechno rovno""")
_assign(1921, "LITHUANIA", "kovno")
_assign(1921, "LATVIA", "riga mitava libava vindava dvinsk rezhitsa")
_assign(1921, "ESTONIA", "reval dorpat valga narva")
_assign(1921, "FINLAND", "vyborg helsingfors")
_assign(1921, "ROMANIA", "bender kishinev")
_assign(1921, "BNSR", "kagan")
_assign(1921, "FER", """verkhneudinsk chita karymskaya kuenga rukhlovo alekseevsk blagoveshchensk obluchye
    khabarovsk""")
_assign(1921, "PRIAMUR", "nikolsk vladivostok")
_assign(1921, "CHINA", "manchuria harbin pogranichnaya")
# остальные узлы 1921 — RSFSR

DEFAULT_REGIME = {1914: "RI", 1919: "RED", 1921: "RSFSR"}

# Связи между режимами: множитель пропускной способности на стыке (по умолчанию 0 — фронт/закрытая граница).
# Те же пары образуют «торговые зоны» для модели спроса.
LINKS = {
    1914: {("RI", "KVZHD"): 1.0},
    1919: {("KOLCHAK", "KVZHD"): 1.0, ("NWA", "ESTONIA"): 0.5, ("AZ", "GE"): 0.5, ("GE", "AM"): 0.5, ("GE", "BATUM"): 0.5},
    1921: {("RSFSR", "UKR"): 1.0, ("RSFSR", "BSSR"): 1.0, ("UKR", "BSSR"): 1.0,
           ("RSFSR", "TRANSCAUC"): 0.8, ("RSFSR", "BNSR"): 0.8, ("RSFSR", "FER"): 0.8},
}

# Ручные поправки к рёбрам (множители) по годам; причина — в подписи.
EDGE_OVERRIDES = {
    1914: {("vologda", "plesetsk"): (1.0, "узкая колея до перешивки 1914–1916")},
    1921: {("obluchye", "khabarovsk"): (0.0, "Амурский мост у Хабаровска разрушен в 1920 г. (восстановлен к 1925)")},
}
# Транссиб Омск–Карымская к 1916 г. в основном двухпутный — класс A после 1916.
DOUBLED_AFTER_1916 = [("omsk", "novonikolaevsk"), ("novonikolaevsk", "taiga"), ("taiga", "krasnoyarsk"),
                      ("krasnoyarsk", "irkutsk"), ("irkutsk", "verkhneudinsk"), ("verkhneudinsk", "chita"),
                      ("chita", "karymskaya")]
# После перешивки Вологда–Архангельск (1916) класс C вместо D.
REGAUGED_AFTER_1916 = [("vologda", "plesetsk"), ("plesetsk", "obozerskaya"), ("obozerskaya", "arkhangelsk")]

# ---------------------------------------------------------------- население 1920–1921 (переопределения)
# Перепись 1920 г. / оценки — округлённо; прочие города ×0.85 к 1914.
POP_1921 = {"spb": 720, "msk": 1030, "kiev": 370, "odessa": 430, "kharkov": 285, "baku": 255, "tiflis": 330,
            "tashkent": 280, "saratov": 190, "kazan": 145, "samara": 175, "ekaterinoslav": 160,
            "rostov": 180, "nnovgorod": 70}
POP_1919 = {"spb": 900, "msk": 1100}  # оценки на осень 1919 г.
URBAN_SHRINK = {1914: 1.0, 1919: 0.9, 1921: 0.85}

# ---------------------------------------------------------------- спрос и предложение, 1914, Мт/год
# Зерно: товарный излишек (исток) по хинтерланду узла.
GRAIN_SRC = {
    "dolinskaya": 1.3, "znamenka": 0.7, "birzula": 0.7, "sinelnikovo": 1.0, "melitopol": 1.0, "dzhankoy": 0.4,
    "poltava": 0.7, "kremenchug": 0.3, "kupyansk": 0.4, "lozovaya": 0.4, "kazatin": 0.5, "zhmerinka": 0.6,
    "bender": 0.5, "millerovo": 0.7, "likhaya": 0.3, "tikhoretskaya": 1.3, "ekaterinodar": 0.6, "armavir": 0.8,
    "minvody": 0.3, "kursk": 0.4, "voronezh": 0.5, "tambov": 0.8, "kozlov": 0.3, "yelets": 0.5, "orel": 0.3,
    "liski": 0.3, "balashov": 0.5, "povorino": 0.4, "rtishchevo": 0.4, "penza": 0.4, "ryazhsk": 0.2,
    "samara": 1.1, "saratov": 0.8, "syzran": 0.3, "simbirsk": 0.3, "kamyshin": 0.4, "tsaritsyn": 0.3,
    "uralsk": 0.3, "orenburg": 0.6, "ufa": 0.5, "chelyabinsk": 0.5, "kurgan": 0.6, "petropavlovsk": 0.4,
    "omsk": 0.7, "barnaul": 0.6, "novonikolaevsk": 0.2, "ruzaevka": 0.2,
}
# Зерно: дефицит потребления сверх городского (сельские потребляющие губернии, Финляндия, Туркестан).
GRAIN_EXTRA_DEM = {
    "msk": 1.3, "spb": 0.8, "ivanovo": 0.3, "tver": 0.2, "yaroslavl": 0.2, "kaluga": 0.2, "smolensk": 0.2,
    "vologda": 0.3, "arkhangelsk": 0.1, "vitebsk": 0.3, "minsk": 0.3, "vilna": 0.3, "kovno": 0.2,
    "grodno": 0.2, "mogilev": 0.2, "perm": 0.4, "ekaterinburg": 0.3, "helsingfors": 0.4, "tashkent": 0.3,
    "kokand": 0.3, "andijan": 0.2, "samarkand": 0.1, "baku": 0.2, "tiflis": 0.3, "warsaw": 0.3, "lodz": 0.2,
    "pskov": 0.1, "vyatka": 0.1, "irkutsk": 0.1, "vladivostok": 0.1,
}
GRAIN_PER_CAPITA_URBAN = 0.25  # т/чел/год — привозной хлеб на горожанина
# Экспорт зерна через порты (только 1914), Мт/год.
GRAIN_EXPORT_1914 = {"odessa": 2.0, "nikolaev": 1.6, "novorossiysk": 1.4, "rostov": 0.9, "taganrog": 0.3,
                     "mariupol": 0.3, "riga": 0.6, "libava": 0.3, "reval": 0.2, "spb": 0.6, "sevastopol": 0.1}

# Уголь (каменный; дрова, нефть и торф не моделируются).
COAL_SRC = {"yuzovka": 7.0, "debaltsevo": 4.5, "lugansk": 3.5, "sosnowiec": 6.0, "kizel": 0.9, "tula": 0.4,
            "irkutsk": 0.9, "taiga": 0.7}
COAL_IMPORT_1914 = {"spb": 4.5, "riga": 0.5}  # привозной (британский) уголь через порты — только 1914
COAL_DEM = {
    "spb": 5.0, "msk": 3.0, "ivanovo": 0.6, "vladimir": 0.3, "yaroslavl": 0.3, "tver": 0.3, "nnovgorod": 0.4,
    "tula": 0.6, "bryansk": 0.4, "orel": 0.2, "kursk": 0.2, "voronezh": 0.3, "kozlov": 0.2, "kharkov": 0.8,
    "ekaterinoslav": 1.2, "alexandrovsk": 0.2, "kiev": 0.6, "odessa": 0.5, "nikolaev": 0.4, "rostov": 0.6,
    "taganrog": 0.3, "mariupol": 0.5, "tsaritsyn": 0.4, "saratov": 0.4, "samara": 0.3, "kazan": 0.2,
    "penza": 0.1, "perm": 0.3, "ekaterinburg": 0.2, "warsaw": 1.2, "lodz": 1.0, "riga": 0.6, "vilna": 0.2,
    "minsk": 0.2, "smolensk": 0.1, "novorossiysk": 0.2, "sevastopol": 0.4, "omsk": 0.3, "krasnoyarsk": 0.2,
    "irkutsk": 0.3, "vladivostok": 0.3, "harbin": 0.2, "tashkent": 0.1, "lozovaya": 0.3, "liski": 0.2,
    "gryazi": 0.2, "kupyansk": 0.1, "vologda": 0.1,
}

# Год-специфические множители производства по узлам (сверх prod_factor года).
GRAIN_SRC_FACTOR = {
    1921: {  # голод 1921: Поволжье, Приуралье и юг Украины — недород; Тамбовщина разорена
        **{k: 0.0 for k in "samara saratov syzran simbirsk kamyshin tsaritsyn uralsk orenburg ufa chelyabinsk "
                              "ruzaevka penza".split()},
        **{k: 0.3 for k in "dolinskaya sinelnikovo melitopol dzhankoy birzula znamenka".split()},
        "tambov": 0.4, "kozlov": 0.6, "balashov": 0.5, "rtishchevo": 0.5,
        **{k: 1.6 for k in "omsk petropavlovsk kurgan barnaul novonikolaevsk".split()},  # Сибирь — главный донор
    },
}
# Потребность в продовольственной помощи (1921), Мт/год — «потребность», не фактические перевозки.
FAMINE_NEED_1921 = {"samara": 0.5, "saratov": 0.4, "kazan": 0.3, "simbirsk": 0.25, "ufa": 0.3, "orenburg": 0.2,
                    "tsaritsyn": 0.2, "uralsk": 0.15, "chelyabinsk": 0.15, "syzran": 0.1, "kamyshin": 0.1,
                    "alexandrovsk": 0.12, "ekaterinoslav": 0.1, "nikolaev": 0.1, "melitopol": 0.1}

COAL_FACTOR = {1914: 1.0, 1919: 0.4, 1921: 0.25}  # добыча и промышленный спрос относительно 1913–14

# Военное снабжение (только 1919), гружёных вагонов/сутки — сценарные величины.
# Истоки — базы снабжения; стоки — фронтовые станции, по весам.
MILITARY_1919 = {
    "RED": dict(total=600, sources={"msk": 0.5, "tula": 0.3, "spb": 0.1, "nnovgorod": 0.1},
                sinks={"tula": 0.12, "bryansk": 0.10, "yelets": 0.10, "gryazi": 0.08,  # Южный фронт
                       "balashov": 0.06, "kamyshin": 0.05, "saratov": 0.04,            # Юго-Восточный
                       "kurgan": 0.10, "tyumen": 0.05,                                 # Восточный
                       "orsha": 0.04, "zhlobin": 0.03, "polotsk": 0.03, "dvinsk": 0.03, "gomel": 0.03,  # Западный
                       "spb": 0.04, "pskov": 0.03,                                     # Петроград
                       "aktyubinsk": 0.03, "uralsk": 0.02,                             # Туркестанский
                       "plesetsk": 0.01, "petrozavodsk": 0.01}),                       # Северный
    "AFSR": dict(total=300, sources={"novorossiysk": 0.5, "rostov": 0.25, "ekaterinodar": 0.25},
                 sinks={"orel": 0.25, "voronezh": 0.12, "liski": 0.05, "povorino": 0.10, "tsaritsyn": 0.12, "bakhmach": 0.08, "kiev": 0.08, "kazatin": 0.08,
                        "sinelnikovo": 0.06, "melitopol": 0.06}),
    "KOLCHAK": dict(total=200, sources={"vladivostok": 0.4, "omsk": 0.6},
                    sinks={"petropavlovsk": 0.7, "omsk": 0.3}),
}
