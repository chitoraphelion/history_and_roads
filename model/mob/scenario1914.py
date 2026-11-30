"""Сценарий: сосредоточение 4-й и 5-й армий и всех полевых частей Казанского ВО по плану № 19 (вариант А), 1914.

Источники — id карточек в sources/evidence/*.yaml; «доп.» — допущение (в отчёте перечислены отдельно).
М1 = 18 (31) июля 1914 г.
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import network_data as ND  # noqa: E402
from engine import Lot, Network, Road, Section  # noqa: E402

EXTRA_NODES = {
    "ranenburg": ("Раненбург", 53.24, 39.97),
    "sukhinichi": ("Сухиничи", 54.10, 35.34),
    "kholm": ("Холм", 51.13, 23.47),
    "siedlce": ("Седлец", 52.17, 22.29),
    "lukov": ("Луков", 51.93, 22.38),
    "kobrin": ("Кобрин", 52.21, 24.36),
    "vladimir_vol": ("Владимир-Волынский", 50.85, 24.32),
    "sarny": ("Сарны", 51.34, 26.60),
    "vyazma": ("Вязьма", 55.21, 34.30),
    "volkovysk": ("Волковыск", 53.15, 24.45),
    "dubno": ("Дубно", 50.42, 25.74),
    "arzamas": ("Арзамас", 55.39, 43.84),
    "ekaterinburg": ("Екатеринбург", 56.84, 60.61),
}


def coord(n):
    if n in EXTRA_NODES:
        return EXTRA_NODES[n][1], EXTRA_NODES[n][2]
    return ND.NODES[n][1], ND.NODES[n][2]


def name(n):
    return EXTRA_NODES[n][0] if n in EXTRA_NODES else ND.NODES[n][0]


def km(u, v, detour=1.15):
    (a, b), (c, d) = coord(u), coord(v)
    p1, p2 = math.radians(a), math.radians(c)
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(d - b) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h)) * detour


# Воинская пропускная способность по дорогам (Зайончковский, с. 136: на 2-й день / при полной готовности).
ROADS = {
    "alex": Road("Александровская", 6, 30, 8, "cm/zai-136: 6 → 22—30 (8-й день)"),
    "poles": Road("Полесские", 5, 16, 6, "zai-136: 4—6 → 12—30; Ушаков: Брянск—Брест 16 по плану № 19"),
    "mkv": Road("Моск.-Киево-Воронежская", 5, 18, 6, "zai-136: 1—10 → 3—18—25 (6-й день)"),
    "mk": Road("Моск.-Курская", 5, 16, 6, "zai-136: 2—8 → 8—20 (6-й день)"),
    "mkzhd": Road("Московско-Казанская", 3, 6, 4, "cm-military-mk: 1—6 → 4—8 (4-й день)"),
    "syzvyaz": Road("Сызрано-Вяземская", 4, 10, 6, "cm-military-sv: 4 → 10 (день — доп. 6)"),
    "samzlat": Road("Самаро-Златоустовская", 5, 12, 6, "cm-military-sz: 4—6 → 8—18 (день — доп.)"),
    "ryazural": Road("Рязано-Уральская", 4, 12, 6, "cm-military-ru: 2—6 → 5—16—20 (день — доп.)"),
    "yugovost": Road("Юго-Восточные", 5, 10, 6, "zai-136: 3—7 → 5—12"),
    "yuzhnye": Road("Южные", 4, 16, 6, "zai-136: 3—6 → 8—24"),
    "vladikavkaz": Road("Владикавказская", 4, 20, 8, "zai-136: 4 → 20 (8-й день)"),
    "rigaorel": Road("Риго-Орловская", 6, 20, 6, "zai-136: 4—8 → 14—30"),
    "yugozap": Road("Юго-Западные", 6, 40, 6, "zai-136: 3—10 → 2—50; Ушаков: Киев—Казатин 40"),
    "privisl": Road("Привислинские", 5, 30, 6, "zai-136: 2—8 → 8—36; участки — задание графика (Ушаков, с. 60)"),
    "petwarsaw": Road("Петербурго-Варшавская", 10, 30, 6, "zai-136: 4—18 → 30"),
    "nikol": Road("Николаевская", 6, 12, 5, "zai-136: 4—8 → 10—14 (5-й день)"),
    "severnye": Road("Северные", 2, 8, 6, "zai-136: 1—3 → 5—10"),
    "perm": Road("Пермская", 1.5, 4, 6, "zai-136: 1—2 → 4"),
    "tashkent": Road("Ташкентская (Самара—Оренбург)", 2.5, 6, 6, "zai-136: 2—3 → 6; cm-turkestan6"),
    "mvr": Road("Моск.-Виндаво-Рыбинская", 3, 9, 5, "zai-136: 2—4 → 4—9 (5-й день)"),
    "nw": Road("Бологое—Седлец (избыток Сев.-Зап. фронта)", 4, 20, 6,
               "ush-upvoso-calc-plan19: избыток магистралей СЗФ 39 пар на две линии — доп. 20 на эту"),
    "ekat": Road("Екатерининская", 3, 12, 8, "zai-136: 2—4 → 4—12—20 (8-й день)"),
    "libromny": Road("Либаво-Роменская", 4, 12, 6, "zai-136: 3—6 → 8—16"),
    "local": Road("подъездные ветви района сосредоточения", 12, 12, 2, "доп."),
}

S = Section
SECTIONS = [
    # --- Казанский округ и Поволжье
    S("kazan", "ruzaevka", km("kazan", "ruzaevka"), "mkzhd", 6, src="ush-east-lift-days: 6 пар Казань—Рузаевка—Рязань"),
    S("ruzaevka", "ryazan", km("ruzaevka", "ryazan"), "mkzhd", 6, src="ush-east-lift-days"),
    S("ryazan", "msk", km("ryazan", "msk"), "mkzhd", 8, src="ush-cap-mkzhd (40/39 общая); воинских — верх 4—8"),
    S("syzran", "ruzaevka", km("syzran", "ruzaevka"), "mkzhd", 8, src="ush-cap-mkzhd: Рузаевка—Батраки 16/17 общая; воинских — доп. 8"),
    S("simbirsk", "ruzaevka", km("simbirsk", "ruzaevka"), "mkzhd", 4, src="доп."),
    S("syzran", "penza", km("syzran", "penza"), "syzvyaz", src="ush-cap-syzran-vyazma"),
    S("penza", "ryazhsk", km("penza", "ryazhsk"), "syzvyaz", src="ush-cap-syzran-vyazma"),
    S("ryazhsk", "tula", km("ryazhsk", "tula"), "syzvyaz", src="ush-cap-syzran-vyazma"),
    S("tula", "kaluga", km("tula", "kaluga"), "syzvyaz", src="ush-cap-syzran-vyazma"),
    S("kaluga", "vyazma", km("kaluga", "vyazma"), "syzvyaz", src="ush-cap-syzran-vyazma (слабейший)"),
    S("samara", "syzran", km("samara", "syzran"), "samzlat", src="cm-batraki3: вторая колея Сызрань—Батраки"),
    S("ufa", "samara", km("ufa", "samara"), "samzlat"),
    S("orenburg", "samara", km("orenburg", "samara"), "tashkent"),
    S("penza", "rtishchevo", km("penza", "rtishchevo"), "ryazural"),
    S("saratov", "rtishchevo", km("saratov", "rtishchevo"), "ryazural"),
    S("rtishchevo", "tambov", km("rtishchevo", "tambov"), "ryazural"),
    S("tambov", "kozlov", km("tambov", "kozlov"), "ryazural"),
    S("kozlov", "ranenburg", km("kozlov", "ranenburg"), "ryazural"),
    S("ranenburg", "ryazhsk", km("ranenburg", "ryazhsk"), "ryazural"),
    S("ryazhsk", "ryazan", km("ryazhsk", "ryazan"), "ryazural"),
    S("ranenburg", "sukhinichi", km("ranenburg", "sukhinichi", 1.25), "ryazural", src="ush-east-lift-days: Раненбург—Смоленск"),
    S("sukhinichi", "smolensk", km("sukhinichi", "smolensk"), "ryazural"),
    S("uralsk", "saratov", km("uralsk", "saratov"), "ryazural", 4, src="доп.: паромная переправа Покровск—Саратов"),
    S("tsaritsyn", "povorino", km("tsaritsyn", "povorino"), "yugovost"),
    S("povorino", "gryazi", km("povorino", "gryazi"), "yugovost"),
    S("gryazi", "kozlov", km("gryazi", "kozlov"), "yugovost"),
    S("gryazi", "voronezh", km("gryazi", "voronezh"), "yugovost"),
    S("gryazi", "yelets", km("gryazi", "yelets"), "yugovost"),
    S("yelets", "orel", km("yelets", "orel"), "yugovost"),
    S("rostov", "voronezh", km("rostov", "voronezh"), "yugovost"),
    S("vyatka", "perm", km("vyatka", "perm"), "perm"),
    S("vyatka", "vologda", km("vyatka", "vologda"), "severnye"),
    S("vologda", "yaroslavl", km("vologda", "yaroslavl"), "severnye"),
    S("yaroslavl", "msk", km("yaroslavl", "msk"), "severnye", 10),
    S("vologda", "spb", km("vologda", "spb"), "severnye"),
    S("nnovgorod", "msk", km("nnovgorod", "msk"), "mk"),
    S("msk", "spb", km("msk", "spb"), "nikol"),
    # --- Центр
    S("msk", "tula", km("msk", "tula"), "mk"),
    S("tula", "orel", km("tula", "orel"), "mk"),
    S("orel", "kursk", km("orel", "kursk"), "mk"),
    S("kursk", "kharkov", km("kursk", "kharkov"), "yuzhnye"),
    S("msk", "vyazma", km("msk", "vyazma"), "alex"),
    S("vyazma", "smolensk", km("vyazma", "smolensk"), "alex"),
    S("smolensk", "minsk", km("smolensk", "minsk"), "alex", src="ush-upvoso-calc-plan19: Смоленск—Брест 33 (здесь 30)"),
    S("minsk", "baranovichi", km("minsk", "baranovichi"), "alex"),
    S("baranovichi", "brest", km("baranovichi", "brest"), "alex"),
    S("msk", "kaluga", km("msk", "kaluga"), "mkv"),
    S("kaluga", "sukhinichi", km("kaluga", "sukhinichi"), "mkv"),
    S("sukhinichi", "bryansk", km("sukhinichi", "bryansk"), "mkv"),
    S("orel", "bryansk", km("orel", "bryansk"), "rigaorel"),
    S("smolensk", "bryansk", km("smolensk", "bryansk", 1.25), "rigaorel"),
    S("bryansk", "gomel", km("bryansk", "gomel"), "poles", src="ush-upvoso-calc-plan19: Брянск—Брест 16"),
    S("gomel", "luninets", km("gomel", "luninets"), "poles"),
    S("luninets", "kobrin", km("luninets", "kobrin"), "poles"),
    S("kobrin", "brest", km("kobrin", "brest"), "poles"),
    S("baranovichi", "luninets", km("baranovichi", "luninets"), "poles", 22, src="cm-cap-baranovichi"),
    S("luninets", "sarny", km("luninets", "sarny"), "poles", 19, src="cm-cap-rovno (20/19)"),
    S("sarny", "rovno", km("sarny", "rovno"), "poles", 19, src="cm-cap-rovno"),
    S("kursk", "bakhmach", km("kursk", "bakhmach"), "mkv"),
    S("bryansk", "bakhmach", km("bryansk", "bakhmach"), "mkv"),
    S("bakhmach", "kiev", km("bakhmach", "kiev"), "mkv"),
    S("voronezh", "kursk", km("voronezh", "kursk"), "mkv"),
    S("kharkov", "poltava", km("kharkov", "poltava"), "yuzhnye"),
    S("poltava", "kiev", km("poltava", "kiev"), "yuzhnye"),
    S("rostov", "kharkov", km("rostov", "kharkov", 1.2), "yuzhnye"),
    S("beslan", "rostov", km("beslan", "rostov", 1.2), "vladikavkaz"),
    S("petrovsk", "beslan", km("petrovsk", "beslan"), "vladikavkaz"),
    # --- Юго-запад
    S("kiev", "kazatin", km("kiev", "kazatin"), "yugozap", 40, src="ush-upvoso-calc-plan19: Киев—Казатин 40"),
    S("kazatin", "zhmerinka", km("kazatin", "zhmerinka"), "yugozap"),
    S("zhmerinka", "proskurov", km("zhmerinka", "proskurov"), "yugozap", 40, src="ush-upvoso-calc-plan19: Жмеринка—Волочиск 40"),
    S("kazatin", "shepetovka", km("kazatin", "shepetovka"), "yugozap"),
    S("shepetovka", "rovno", km("shepetovka", "rovno"), "yugozap"),
    S("rovno", "kovel", km("rovno", "kovel"), "yugozap"),
    S("kiev", "sarny", km("kiev", "sarny"), "yugozap", 16, src="ush-upvoso-calc-plan19: Киев—Сарны 16"),
    S("sarny", "kovel", km("sarny", "kovel"), "yugozap", 16),
    # --- Район сосредоточения (Привислинские; задание военного графика — Ушаков, с. 60)
    S("brest", "kholm", km("brest", "kholm"), "privisl", 42, src="cm-cap-brest"),
    S("kholm", "lublin", km("kholm", "lublin"), "privisl", 30, src="доп."),
    S("kovel", "kholm", km("kovel", "kholm"), "privisl", 30, src="доп."),
    S("brest", "kovel", km("brest", "kovel"), "poles", 16),
    S("kovel", "vladimir_vol", km("kovel", "vladimir_vol"), "local", 12, src="доп."),
    S("brest", "siedlce", km("brest", "siedlce"), "alex", 30),
    S("siedlce", "lukov", km("siedlce", "lukov"), "privisl", 50, src="cm-cap-siedlec"),
    S("lukov", "lublin", km("lukov", "lublin"), "privisl", 45, src="cm-cap-lukov"),
    S("lublin", "ivangorod", km("lublin", "ivangorod"), "privisl", 21, src="cm-cap-ivangorod"),
    S("ivangorod", "warsaw", km("ivangorod", "warsaw"), "privisl", 18, src="cm-cap-pilava (Пилява—Ивангород 18)"),
    S("siedlce", "warsaw", km("siedlce", "warsaw"), "alex", 30),
    # --- Виленский округ (XX корпус)
    S("riga", "dvinsk", km("riga", "dvinsk"), "rigaorel"),
    S("dvinsk", "vilna", km("dvinsk", "vilna"), "petwarsaw"),
    S("vilna", "baranovichi", km("vilna", "baranovichi"), "poles", 21, src="cm-cap-vilna"),
]

SECTIONS += [
    # --- северо-западный запасной коридор (избыток магистралей Сев.-Зап. фронта)
    S("msk", "rzhev", km("msk", "rzhev"), "mvr"),
    S("rzhev", "vluki", km("rzhev", "vluki"), "mvr"),
    S("vluki", "polotsk", km("vluki", "polotsk"), "nw"),
    S("polotsk", "molodechno", km("polotsk", "molodechno"), "nw"),
    S("molodechno", "volkovysk", km("molodechno", "volkovysk"), "nw"),
    S("volkovysk", "siedlce", km("volkovysk", "siedlce"), "nw"),
    S("molodechno", "minsk", km("molodechno", "minsk"), "libromny"),
    # --- юг и юго-запад (3-я армия, казаки)
    S("ekaterinoslav", "znamenka", km("ekaterinoslav", "znamenka", 1.25), "ekat"),
    S("kharkov", "ekaterinoslav", km("kharkov", "ekaterinoslav"), "yuzhnye"),
    S("znamenka", "kiev", km("znamenka", "kiev"), "yugozap"),
    S("znamenka", "birzula", km("znamenka", "birzula"), "yugozap"),
    S("birzula", "zhmerinka", km("birzula", "zhmerinka"), "yugozap"),
    S("rovno", "dubno", km("rovno", "dubno"), "yugozap", 20, src="доп."),
    S("ekaterinodar", "rostov", km("ekaterinodar", "rostov", 1.2), "vladikavkaz"),
    # --- восток: Люберцы—Арзамас (М.-Казанская, 8 пар — ush-cap-mkzhd); выходы Сибирской магистрали
    S("msk", "arzamas", km("msk", "arzamas"), "mkzhd", 8, src="ush-cap-mkzhd: Люберцы—Арзамас 8"),
    S("ekaterinburg", "perm", km("ekaterinburg", "perm"), "perm"),
    S("ekaterinburg", "ufa", km("ekaterinburg", "ufa", 1.3), "samzlat", src="через Челябинск—Златоуст"),
]

# Кандидаты «одной новой линии» и усилений (контрфакты; Ушаков, гл. 6 и 15)
CANDIDATES = {
    "C1": dict(title="Тула—Сухиничи—Барановичи, двухпутная, 45 пар (проект Упвосо)", src="ush-upvoso-new-line",
               new=[("tula", "sukhinichi", 45), ("sukhinichi", "baranovichi", 45)]),
    "C2": dict(title="Вторая колея Сызрань—Пенза—Ряжск (Сызрано-Вяземская)", src="ush-east-lift-days",
               scale={("syzran", "penza"): 2.0, ("penza", "ryazhsk"): 2.0}),
    "C3": dict(title="Вторая колея Раненбург—Сухиничи—Смоленск (Рязано-Уральская)", src="ush-east-lift-days",
               scale={("ranenburg", "sukhinichi"): 2.0, ("sukhinichi", "smolensk"): 2.0}),
    "C4": dict(title="Усиление Казань—Рузаевка—Рязань «до предела» (×2)", src="ush-east-lift-days",
               scale={("kazan", "ruzaevka"): 2.0, ("ruzaevka", "ryazan"): 2.0}),
    "C5": dict(title="Казанбургская (Екатеринбург—Казань) + Арзамас—Шихраны—Казань", src="cm-kazan-unavailable",
               new=[("ekaterinburg", "kazan", 10), ("arzamas", "kazan", 8)]),
    "C6": dict(title="Рокада Лунинец (Пинск)—Ковель, 30 пар", src="ush-upvoso-new-line (Барановичи/Пинск—Ковель)",
               new=[("luninets", "kovel", 30)]),
    "C8": dict(title="Вторая колея по всей Сызрано-Вяземской (Сызрань—Ряжск—Тула—Калуга—Вязьма)", src="ush-east-lift-days; cm/ush с. 39 (требование Упвосо 1912 г.)",
               scale={("syzran", "penza"): 2.0, ("penza", "ryazhsk"): 2.0, ("ryazhsk", "tula"): 2.0,
                      ("tula", "kaluga"): 2.0, ("kaluga", "vyazma"): 2.0}),
    "C9": dict(title="Все три восточных мероприятия Упвосо: Сызрано-Вяземская целиком + Раненбург—Смоленск + Казань—Рязань",
               src="Ушаков, с. 113 («Достигнуть этой цели можно было, увеличив…»)",
               scale={("syzran", "penza"): 2.0, ("penza", "ryazhsk"): 2.0, ("ryazhsk", "tula"): 2.0,
                      ("tula", "kaluga"): 2.0, ("kaluga", "vyazma"): 2.0, ("ranenburg", "sukhinichi"): 2.0,
                      ("sukhinichi", "smolensk"): 2.0, ("kazan", "ruzaevka"): 2.0, ("ruzaevka", "ryazan"): 2.0}),
    "C7": dict(title="Гришино—Канев—Винница (юго-западная магистраль; здесь Екатеринослав—Жмеринка, 30 пар)",
               src="Ушаков, с. 113 (проект Упвосо)", new=[("ekaterinoslav", "zhmerinka", 30)]),
}

# Ёмкость выгрузки, эшелонов в сутки (Ушаков, с. 55: станции района Люблина) — остальное без ограничения.
UNLOAD = {"lublin": 32, "kholm": 22}

# Нормы (доп., привязаны к ush-upvoso-calc-plan19: XVI+XXIV+III Кавк. = 300 эшелонов войск и парков)
ECH_DIV = 36          # пехотная дивизия с артбригадой
ECH_CORPS_TROOPS = 6  # корпусные части
ECH_PARKS = 10        # парки корпуса
ECH_REAR = 6          # тыловые учреждения корпуса
ECH_DIV2 = 40         # второочередная дивизия (с парком)
ECH_CAV = 20          # кавалерийская/казачья дивизия
ECH_CAVBRIG = 8

# Готовность (zai-readiness-kazan; второочередные — «до 2 недель / 3 недели / 3—4 недели», с. 118 — доп. распределение)
R_KVO, R_KVO_PARKS = (6, 11), (9, 13)
R_MVO, R_MVO_PARKS = (5, 7), (8, 10)
R_VILNA, R_VILNA_PARKS = (4, 6), (6, 10)
R_CAUC, R_CAUC_PARKS = (7, 11), (12, 12)


R_KIEV, R_KIEV_PARKS = (4, 6), (6, 10)
R_ODESSA, R_ODESSA_PARKS = (5, 8), (7, 11)
# Закрепление магистралей (Ушаков, гл. 15): 4-я армия — Александровская, Полесские и избыток СЗФ (без линий
# Киевского узла); 3-я армия — без Александровской и избытка СЗФ. 5-я армия — без ограничений (к Ковелю ведут
# и полесские, и киевские линии; иначе плановые 2 дня выгрузки V корпуса недостижимы).
FORBID_45 = ("yugozap",)
FORBID_3 = ("alex", "nw")


def lots_plan19(xx_in_4th_army=True, caucasus3_to="shepetovka", third_army=True, siberia=True, turkestan=True,
                plan_structure=True):
    L = []

    def add(name, unit, o, d, ech, ready, plan=None, group="", src=""):
        forbid = ()
        if plan_structure:
            if group.startswith("4-я"):
                forbid = FORBID_45
            elif group.startswith("3-я"):
                forbid = FORBID_3
        L.append(Lot(name, unit, o, d, ech, ready, plan, group=group, src=src, forbid_roads=forbid))

    # ---- 4-я армия (zai-army4-plan19)
    add("Гренад. к., 1 гд", "Гренадерский", "msk", "kholm", ECH_DIV + 3, R_MVO, (11, 17), "4-я армия")
    add("Гренад. к., 2 гд", "Гренадерский", "msk", "kholm", ECH_DIV + 3, R_MVO, (11, 17), "4-я армия")
    add("Гренад. к., парки", "Гренадерский", "msk", "kholm", ECH_PARKS, R_MVO_PARKS, None, "4-я армия")
    add("XVI к., 41 пд", "XVI", "kazan", "lublin", ECH_DIV + 2, R_KVO, (14, 22), "4-я армия (КВО)", "cm-load41")
    add("XVI к., 45 пд", "XVI", "penza", "lublin", ECH_DIV + 2, R_KVO, (14, 22), "4-я армия (КВО)", "cm-load45")
    add("XVI к., 47 пд", "XVI", "tsaritsyn", "lublin", ECH_DIV + 2, R_KVO, (14, 22), "4-я армия (КВО)", "cm-load47")
    add("XVI к., парки", "XVI", "kazan", "lublin", ECH_PARKS, R_KVO_PARKS, (18, 24), "4-я армия (КВО)")
    add("XVI к., тылы", "XVI", "kazan", "lublin", ECH_REAR, R_KVO_PARKS, (19, 25), "4-я армия (КВО)")
    if xx_in_4th_army:
        add("XX к., 28 пд", "XX", "riga", "lublin", ECH_DIV + 3, R_VILNA, (22, 29), "4-я армия")
        add("XX к., 29 пд", "XX", "dvinsk", "lublin", ECH_DIV + 3, R_VILNA, (22, 29), "4-я армия")
        add("XX к., парки", "XX", "riga", "lublin", ECH_PARKS, R_VILNA_PARKS, None, "4-я армия")
    add("80 пд", "80 пд", "penza", "lukov", ECH_DIV2, (18, 24), (28, 34), "4-я армия (КВО)", "cm-formation80")
    add("82 пд", "82 пд", "saratov", "lukov", ECH_DIV2, (18, 24), (31, 39), "4-я армия (КВО)", "cm-formation82")
    add("83 пд (Самара)", "83 пд", "samara", "ivangorod", ECH_DIV2 // 2, (20, 26), (29, 33), "4-я армия (КВО)", "cm-formation83")
    add("83 пд (Оренбург)", "83 пд", "orenburg", "ivangorod", ECH_DIV2 // 2, (20, 26), (29, 33), "4-я армия (КВО)", "cm-formation83")
    add("Уральская каз. д.", "Уральская", "uralsk", "lublin", ECH_CAV, (15, 20), (33, 39), "4-я армия (КВО)", "cm-ural")
    add("3 Донская каз. д.", "3 Донская", "rostov", "lublin", ECH_CAV, (3, 5), (14, 19), "4-я армия")
    # ---- 5-я армия (cm-army5, cm-v, cm-xvii, cm-xxv, резервные)
    add("V к., 7 пд", "V", "voronezh", "kovel", ECH_DIV + 3, R_MVO, (11, 12), "5-я армия", "cm-load7")
    add("V к., 10 пд", "V", "nnovgorod", "kovel", ECH_DIV + 3, R_MVO, (11, 12), "5-я армия", "cm-load10")
    add("V к., парки", "V", "voronezh", "kovel", ECH_PARKS, R_MVO_PARKS, (19, 23), "5-я армия")
    add("XVII к., 3 пд", "XVII", "kaluga", "kovel", ECH_DIV + 3, R_MVO, (12, 18), "5-я армия", "cm-load3")
    add("XVII к., 35 пд", "XVII", "ryazan", "kovel", ECH_DIV + 3, R_MVO, (12, 18), "5-я армия", "cm-load35")
    add("XVII к., парки", "XVII", "msk", "kovel", ECH_PARKS, R_MVO_PARKS, (17, 21), "5-я армия")
    add("XXV к., 3 гд", "XXV", "msk", "vladimir_vol", ECH_DIV + 3, R_MVO, (15, 22), "5-я армия")
    add("XXV к., 46 пд", "XXV", "yaroslavl", "vladimir_vol", ECH_DIV + 3, R_MVO, (15, 22), "5-я армия", "cm-load46")
    add("XXV к., парки", "XXV", "msk", "vladimir_vol", ECH_PARKS, R_MVO_PARKS, (19, 23), "5-я армия")
    add("55 пд", "55 пд", "msk", "brest", ECH_DIV2, (12, 16), (17, 28), "5-я армия", "cm-reserve55")
    add("61 пд", "61 пд", "nnovgorod", "brest", ECH_DIV2, (12, 16), (22, 26), "5-я армия", "cm-reserve61")
    add("70 пд", "70 пд", "kiev", "kobrin", ECH_DIV2, (10, 14), (15, 20), "5-я армия", "cm-reserve70")
    add("81 пд", "81 пд", "yaroslavl", "kobrin", ECH_DIV2, (14, 18), (23, 32), "5-я армия", "cm-reserve81")
    add("4 Донская каз. д.", "4 Донская", "rostov", "kholm", ECH_CAV, (12, 16), (23, 27), "5-я армия", "cm-don4")
    add("5 Донская каз. д.", "5 Донская", "rostov", "kholm", ECH_CAV, (16, 20), (28, 30), "5-я армия", "cm-don5")
    add("2 отд. кав. бр.", "2 отд. кав. бр.", "orel", "kholm", ECH_CAVBRIG, (2, 3), (7, 8), "5-я армия", "cm-cavbrig2")
    add("3 отд. кав. бр.", "3 отд. кав. бр.", "voronezh", "kovel", ECH_CAVBRIG, (2, 3), (8, 9), "5-я армия", "cm-cavbrig3")
    # ---- прочие части КВО и восточные потоки
    add("XXIV к., 48 пд", "XXIV", "samara", "proskurov", ECH_DIV + 3, R_KVO, (20, 40), "3-я армия (КВО)", "cm-load48")
    add("XXIV к., 49 пд", "XXIV", "perm", "proskurov", ECH_DIV + 3, R_KVO, (20, 40), "3-я армия (КВО)", "cm-load49")
    add("XXIV к., парки", "XXIV", "samara", "proskurov", ECH_PARKS, R_KVO_PARKS, (49, 49), "3-я армия (КВО)")
    add("III Кавк. к., 21 пд", "III Кавказский", "beslan", caucasus3_to, ECH_DIV + 3, R_CAUC, (29, 40), "3-я армия", "cm-load21")
    # 52 пд: Темир-Хан-Шура → подход к ж/д у Петровска (+1 сут, доп.)
    add("III Кавк. к., 52 пд", "III Кавказский", "petrovsk", caucasus3_to, ECH_DIV + 3, (R_CAUC[0] + 1, R_CAUC[1] + 1), (29, 40), "3-я армия", "cm-load52")
    add("III Кавк. к., парки", "III Кавказский", "beslan", caucasus3_to, ECH_PARKS, R_CAUC_PARKS, None, "3-я армия")
    add("77 пд", "77 пд", "kazan", "warsaw", ECH_DIV2, (20, 26), (34, 40), "2-я армия (КВО)", "cm-formation77")
    add("84 пд (Вятка)", "84 пд", "vyatka", "spb", ECH_DIV2 // 2, (20, 26), (26, 36), "6-я армия (КВО)", "cm-formation84")
    add("84 пд (Пермь)", "84 пд", "perm", "spb", ECH_DIV2 // 2, (20, 26), (26, 36), "6-я армия (КВО)", "cm-formation84")
    add("Оренбургская каз. д.", "Оренбургская", "orenburg", "spb", ECH_CAV, (4, 6), (20, 28), "6-я армия (КВО)", "cm-orenburg")
    if third_army:  # Зайончковский, с. 261 (zaionchkovsky1926:257); пункты посадки — по корпусным штабам (доп.)
        add("VII к., 13 пд", "VII", "ekaterinoslav", "proskurov", ECH_DIV + 3, R_ODESSA, (9, 17), "3-я армия", "cm-vii")
        add("VII к., 34 пд", "VII", "ekaterinoslav", "proskurov", ECH_DIV + 3, R_ODESSA, (9, 17), "3-я армия", "cm-vii")
        add("VII к., парки", "VII", "ekaterinoslav", "proskurov", ECH_PARKS + ECH_REAR, R_ODESSA_PARKS, (15, 21), "3-я армия", "cm-vii")
        add("IX к., 5 и 42 пд", "IX", "kiev", "dubno", 2 * ECH_DIV + 6, R_KIEV, (7, 12), "3-я армия", "cm-ix")
        add("IX к., парки", "IX", "kiev", "dubno", ECH_PARKS + ECH_REAR, R_KIEV_PARKS, (12, 18), "3-я армия", "cm-ix")
        add("X к., 9 и 31 пд", "X", "kharkov", "shepetovka", 2 * ECH_DIV + 6, R_KIEV, (11, 18), "3-я армия", "cm-x")
        add("X к., парки", "X", "kharkov", "shepetovka", ECH_PARKS + ECH_REAR, R_KIEV_PARKS, (12, 21), "3-я армия", "cm-x")
        add("XXI к., 33 и 44 пд", "XXI", "kiev", "dubno", 2 * ECH_DIV + 6, R_KIEV, (7, 15), "3-я армия", "cm-xxi")
        add("60 пд", "60 пд", "poltava", "shepetovka", ECH_DIV2, (10, 14), (12, 17), "3-я армия", "cm-reserve60")
        add("65 пд", "65 пд", "kazatin", "zhmerinka", ECH_DIV2, (8, 12), (10, 17), "3-я армия", "cm-reserve65")
        add("69 пд", "69 пд", "kursk", "rovno", ECH_DIV2, (12, 16), (18, 22), "3-я армия", "cm-reserve69")
        add("78 пд", "78 пд", "kiev", "rovno", ECH_DIV2, (14, 16), (17, 19), "3-я армия", "cm-reserve78")
        add("10 кд", "10 кд", "kharkov", "dubno", ECH_CAV, (2, 4), (5, 7), "3-я армия")
        add("1 Кавк. каз. д.", "1 Кавк. каз.", "beslan", "dubno", ECH_CAV, (4, 6), (13, 19), "3-я армия", "cm-cauc-cossacks")
        add("1 Куб. каз. д.", "1 Кубанская", "ekaterinodar", "proskurov", ECH_CAV, (5, 8), (19, 22), "3-я армия", "cm-kuban1")
        add("2 Куб. каз. д.", "2 Кубанская", "ekaterinodar", "proskurov", ECH_CAV, (6, 9), (20, 27), "3-я армия", "cm-kuban2")
        add("Терская каз. д.", "Терская", "beslan", "proskurov", ECH_CAV, (7, 10), (25, 29), "3-я армия", "cm-terek")
    # фоновые восточные потоки (особое задание: 8 воинских поездов — cm-siberia8; туркестанские 6 пар — cm-turkestan6)
    if siberia:
        # выход к Волге/Каме: готовность Омского округа 11—16 + ~1500 км по Сибирской магистрали (доп.)
        # вес 0,5: транзит сибирских корпусов уступает перевозкам по сосредоточению (доп.)
        L.append(Lot("Сибирские эшелоны", "Сибирь", "ekaterinburg", "warsaw", 8 * 38, (22, 59), None, group="фон",
                     background=True, weight=0.5))
    if turkestan:
        L.append(Lot("Туркестанские эшелоны", "Туркестан", "orenburg", "warsaw", 6 * 25, (16, 40), None, group="фон",
                     background=True, weight=0.5))
    return L


def network(speed=250.0, dt=0.5, cap_override=None, extra_sections=(), road_overrides=None, candidate=None):
    roads = dict(ROADS)
    roads["new"] = Road("новая линия (контрфакт)", 1e9, 1e9, 2)
    cap_override = dict(cap_override or {})
    extra_sections = list(extra_sections)
    if candidate:
        c = CANDIDATES[candidate]
        for (u, v, p) in c.get("new", []):
            extra_sections.append(Section(u, v, km(u, v), "new", p, src=c["src"]))
        cap_override.update(c.get("scale", {}))
    for k, v in (road_overrides or {}).items():
        roads[k] = v
    return Network(list(SECTIONS) + list(extra_sections), roads, speed_km_day=speed, dt=dt,
                   unload=dict(UNLOAD), cap_override=dict(cap_override or {}))
