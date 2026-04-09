"""
3-level deterministic request parser.
Level A: structured input (chips, clarifier, saved profile)
Level B: rule-based dictionaries
Level C: AI fallback (only when A+B signals are still weak)
"""
from __future__ import annotations

import datetime
import json
import json as _json
import logging
import re
from dataclasses import dataclass, field
from typing import Optional

from bot.services.dietary import canonicalize_restrictions, canonicalize_restriction

logger = logging.getLogger(__name__)


@dataclass
class RecommendationRequest:
    location: Optional[tuple[float, float]] = None
    time_budget_min: Optional[int] = None
    budget_limit_rub: Optional[int] = None
    budget_scope: Optional[str] = None          # per_person/total/per_option/unknown
    budget_strict: bool = False                  # True when budget is a hard ceiling
    strictness_level: Optional[str] = None      # hard_medical/hard_non_medical/soft_preference/safe_mode
    occasion_type: Optional[str] = None         # meeting/family/date/solo/friends/lunch/...
    service_mode: Optional[str] = None          # backwards-compatible merged mode
    service_mode_required: Optional[str] = None
    service_mode_preferred: Optional[str] = None
    goal_type: Optional[str] = None             # primary goal for legacy consumers
    goal_tags: list[str] = field(default_factory=list)
    party_size: Optional[int] = None
    today_constraints: list[str] = field(default_factory=list)
    query_text: Optional[str] = None
    parser_level_used: str = "structured"
    parser_confidence: float = 1.0
    soft_exclusions: list[str] = field(default_factory=list)
    hard_allergens: list[str] = field(default_factory=list)
    anchor_type: Optional[str] = None           # current/home/office/metro/route/...
    location_source: Optional[str] = None       # gps/home/work/query
    familiarity_bias: Optional[str] = None      # prefer_new/prefer_familiar/trust
    clarify_flags: list[str] = field(default_factory=list)
    cuisine_bias: Optional[str] = None
    exact_dish: Optional[str] = None
    request_family: Optional[str] = None
    intent_consumption: Optional[str] = None    # full_meal/light_meal/snack/breakfast/coffee_and_food/drink_only/dessert_only


RESTRICTION_RULES: list[tuple[str, str, str]] = [
    (r"аллерги\w*\s+на\s+(?:молок|лактоз)", "hard", "no_dairy"),
    (r"непереносим\w*\s+лактоз", "hard", "no_dairy"),
    (r"аллерги\w*\s+на\s+(?:орех|арахис|кешью|фисташ)", "hard", "no_nuts"),
    (r"аллерги\w*\s+на\s+рыб", "hard", "no_fish"),
    (r"аллерги\w*\s+на\s+(?:морепродукт|ракообраз)", "hard", "no_seafood"),
    (r"аллерги\w*\s+на\s+яйц", "hard", "no_eggs"),
    (r"аллерги\w*\s+на\s+глютен|целиаки", "hard", "no_gluten"),
    (r"severe\s+intolerance.*глютен", "hard", "no_gluten"),
    (r"\bвеган\w*", "hard", "vegan"),
    (r"\bхаляль\b", "hard", "halal"),
    (r"\bкошер", "hard", "kosher"),
    (r"без\s+свинин", "hard", "no_pork"),
    (r"без\s+молочк.*не\s+аллерги|не\s+аллерги.*без\s+молочк", "soft", "no_dairy"),
    (r"без\s+молочк", "soft", "no_dairy"),
    (r"без\s+лактоз", "soft", "no_dairy"),
    (r"без\s+глютен", "soft", "no_gluten"),
    (r"без\s+орех", "soft", "no_nuts"),
    (r"без\s+мяс\w*", "soft", "no_meat"),
    (r"без\s+рыб", "soft", "no_fish"),
    (r"без\s+морепродукт", "soft", "no_seafood"),
    (r"без\s+яиц", "soft", "no_eggs"),
    (r"без\s+сои", "soft", "no_soy"),
    (r"без\s+кунжут", "soft", "no_sesame"),
    (r"не\s+хочу\s+рыб", "soft", "no_fish"),
    (r"\bno\s+dairy\b", "soft", "no_dairy"),
    (r"не\s+люблю\s+молочк", "soft", "no_dairy"),
    (r"не\s+ем\s+мяс", "soft", "no_meat"),
    (r"не\s+ем\s+\w+\s+и\s+рыб", "soft", "no_fish"),  # "не ем мясо и рыбу"
    (r"\bово[-\s]?лакто\s+вегетариан\w*|лакто[-\s]?ово\s+вегетариан\w*", "soft", "vegetarian_lacto_ovo"),
    (r"без\s+(?:курицы|индейки|птицы|курятины)", "soft", "no_poultry"),
    (r"не\s+ем\s+(?:курицу|птицу|курятину|индейку)", "soft", "no_poultry"),
    (r"\bвегетариан\w*", "soft", "vegetarian"),
    (r"не\s+ем\s+рыб", "soft", "no_fish"),
]


HARD_RESTRICTION_INGREDIENTS: list[tuple[str, str]] = [
    (r"молок|молочк|лактоз|сливк|milk|dairy", "no_dairy"),
    (r"орех|арахис|кешью|фисташ", "no_nuts"),
    (r"рыб", "no_fish"),
    (r"морепродукт|кревет|ракообраз|мид|устриц|кальмар", "no_seafood"),
    (r"яйц|яиц|egg|майонез", "no_eggs"),
    (r"глютен|пшениц", "no_gluten"),
    (r"сои|соя|соев|soy|тофу|tofu|мисо|miso", "no_soy"),
    (r"кунжут|тахини", "no_sesame"),
    (r"сельдер", "no_celery"),
]


SOFT_EXCLUSION_RULES: list[tuple[str, str]] = [
    (r"без\s+остр\w*|не\s+остр\w*|не\s+люблю\s+остр|не\s+слишком\s+остр\w*|без\s+экстремальн\w*\s+острот", "low_spice"),
    (r"без\s+гриб", "no_mushrooms"),
    (r"без\s+сливоч\w*|без\s+сливок|сливочн\w*\s+блюд|сливочн\w*\s+соус", "no_creamy"),
    (r"без\s+жарен|не\s+хочу\s+жарен", "no_fried"),
    (r"без\s+сладк\w*\s+соус", "no_sweet_sauce"),
    (r"без\s+сладк\w*\s+маринад", "no_sweet_marinade"),
    (r"без\s+сладк\w*\s+напит|без\s+десерт", "no_sugar_drinks"),
    (r"без\s+лук", "no_onion"),
    (r"без\s+чеснок|не\s+хочу\s+чеснок", "no_garlic"),
    (r"без\s+майонез|майонезн\w*", "no_mayo"),
    (r"без\s+риса", "no_rice"),
    (r"без\s+паст", "no_pasta"),
    (r"без\s+хлеб", "no_bread"),
    (r"без\s+кинз|без\s+кориандр|не\s+люблю\s+кориандр", "no_cilantro"),
    (r"без\s+кумин|не\s+люблю\s+кумин", "no_cumin"),
    (r"без\s+бобов|без\s+бобов\w*", "no_legumes"),
    (r"без\s+уксус|без\s+маринад", "no_vinegar"),
    (r"без\s+баклажан", "no_eggplant"),
    (r"без\s+копч[её]н", "no_smoked"),
    (r"без\s+томатн\w*\s+кислот|без\s+томатн\w*\s+кисл", "low_tomato_acid"),
    (r"не\s+хочу\s+сладк\w*\s+вкус|без\s+сладк\w*\s+вкус", "no_sweet_profile"),
    (r"без\s+слишком\s+ярк\w*\s+соус", "low_sauce"),
    (r"нейтральн\w*\s+по\s+вкус|без\s+экстремальн\w*\s+сочетан", "neutral_flavor"),
    (r"не\s+хочу\s+холодн\w*|только\s+т[её]пл", "warm_only"),
    (r"не\s+хочу\s+очень\s+жирн\w*\s+мяс|не\s+хочу\s+тяж[её]л\w*\s+мяс|без\s+тяж[её]л\w*\s+мяс", "lean_meat_pref"),
    (r"без\s+тяж[её]л\w*\s+гарнир", "no_heavy_sides"),
    (r"не\s+хочу\s+яйц\w*\s+сверху|не\s+хочу\s+блюд\w*\s+с\s+яйц", "no_egg_topping"),
    (r"пересолен|без\s+пересол|по\s+соли", "low_salt"),
    (r"без\s+молочн\w*\s+коктейл", "no_dairy_shakes"),
    (r"не\s+хочу\s+пицц|без\s+пицц", "no_pizza"),
    (r"реб[её]нк\w*.*не\s+будет\s+слишком\s+остр|реб[её]нк\w*.*не\s+ест\s+остр|не\s+ест\s+остр", "low_spice"),
]


BUDGET_PATTERNS: list[tuple[str, object, bool]] = [
    # (pattern, extractor, strict)
    (r"до\s*(\d{3,5})\s*(?:₽|рублей|рубл[её]й|рублях|рубл|руб|р\.?)?", lambda m: int(m.group(1)), True),
    (r"не\s+более\s*(\d{3,5})", lambda m: int(m.group(1)), True),
    (r"не\s+дороже\s*(\d{3,5})", lambda m: int(m.group(1)), True),
    (r"максимум\s*(\d{3,5})", lambda m: int(m.group(1)), True),
    (r"в\s+пределах\s*(\d{3,5})", lambda m: int(m.group(1)), True),
    (r"бюджет\s+до\s*(\d{3,5})", lambda m: int(m.group(1)), True),
    (r"бюджет\s*(\d{3,5})", lambda m: int(m.group(1)), False),
    (r"за\s*(\d{3,5})\s*(?:₽|рублей|рубл[её]й|рублях|рубл|руб|р\.?)", lambda m: int(m.group(1)), False),
    (r"в\s*(\d{3,5})\s*(?:₽|рублей|рубл[её]й|рублях|рубл|руб|р\.?)", lambda m: int(m.group(1)), False),
    (r"(\d{3,5})\s*(?:₽|рублей|рубл[её]й|рублях|рубл|руб|р\.?)", lambda m: int(m.group(1)), False),
    (r"д[её]шево|недорого|бюджетно|подешевле", lambda m: 700, False),
    (r"средн", lambda m: 1200, False),
    (r"без\s+ограничений|без\s+лимита|деньги\s+не\s+важн|любой\s+бюджет", None, False),
]


TIME_PATTERNS: list[tuple[str, object]] = [
    (r"(\d+)\s*мин(?:ут)?", lambda m: int(m.group(1))),
    (r"(\d+)\s*минутах\s+пешком", lambda m: int(m.group(1))),
    (r"(\d+)\s*метр", lambda m: max(5, round(int(m.group(1)) / 80))),
    (r"(\d+)\s*км", lambda m: max(8, round(int(m.group(1)) * 12))),
    (r"полчаса", lambda m: 30),
    (r"быстро|срочно|скоро|перекус|не\s+опоздать|без\s+очеред", lambda m: 15),
    (r"между\s+встреч", lambda m: 20),
    (r"не\s+спешу|неспешно|никуда\s+не\s+тороплюсь", lambda m: 90),
]


ANCHOR_RULES: list[tuple[str, str, str]] = [
    (r"по\s+пути(?:\s+(?:к|на))?|по\s+дороге|в\s+дороге|на\s+маршрут|маршрут", "route", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+офис|с\s+работы|к\s+офис", "office", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+дом|домой|из\s+дома", "home", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+метро|у\s+станци", "metro", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+коворкинг", "coworking", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+фитнес|(?:рядом\s+с|рядом|около|возле|у)\s+спортзал|после\s+бассейна", "gym", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+вокзал|(?:рядом|около|возле|у)\s+станци|в\s+аэропорт", "station", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+гостиниц|после\s+перел[её]та", "hotel", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+клиник", "clinic", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+школ", "school", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+парковк", "parking", "query"),
    (r"(?:рядом\s+с|рядом|около|возле|у)\s+парк", "park", "query"),
    (r"патрик", "patriki", "query"),
    (r"тверск", "tverskaya", "query"),
    (r"краснопреснен", "krasnopresnenskaya", "query"),
    (r"белорусск", "metro", "query"),
    (r"в\s+центре", "center", "query"),
]


SERVICE_MODE_RULES: list[tuple[str, str, str]] = [
    (r"доставк|delivery|привезти|привезите|на\s+дом", "delivery", "required"),
    (r"с\s+собой|навынос|на\s+вынос|только\s+самовывоз|самовывоз|grab[-\s]?and[-\s]?go|takeout|takeaway|взять\s+еду|в\s+машине|не\s+ждать\s+внутри", "takeaway", "required"),
    (r"посидеть|сесть|в\s+заведени|в\s+кафе|в\s+ресторан|на\s+месте|именно\s+на\s+месте|поесть\s+внутри|поесть\s+именно\s+в\s+зале|спокойн\w*\s+зал|dine[-\s]?in", "dine_in", "required"),
    (r"без\s+посадки|без\s+официанта|counter|готовый\s+набор", "takeaway", "preferred"),
]


OCCASION_RULES: list[tuple[str, str]] = [
    (r"делов\w*\s+встреч|делов\w*|переговор|с\s+клиент|бизнес|инвестор|обсудить\s+проект", "meeting"),
    (r"с\s+детьми|с\s+реб[её]нк|детск\w*\s+меню|семь[яи]|детям", "family"),
    (r"свидани|романтич", "date"),
    (r"день\s+рождени|юбилей|праздник|отмечать|отметить|банкет|корпоратив", "celebration"),
    (r"\bодин\b|\bодна\b|\bсам\b|\bсама\b|в\s+одиночестве", "solo"),
    (r"компани|команда|коллег|на\s+троих|на\s+четверых|для\s+команды", "friends"),
    (r"на\s+двоих|для\s+двоих|пара|партн[её]р|с\s+женой|с\s+мужем|с\s+девушкой|с\s+парнем|с\s+возлюбленн\w*|вдвоём|вдвоем", "pair"),
    (r"кофе|кофейня", "coffee"),
    (r"завтрак|brunch|бранч|омлет|сырник|шакшук", "breakfast"),
    (r"обед|ланч|lunch", "lunch"),
    (r"ужин|вечер|поужинать", "dinner"),
    (r"после\s+трен|после\s+зала|после\s+пробежк|после\s+кардио|после\s+силов", "post_workout"),
    (r"после\s+работы|отдохнуть|расслабиться|отдых", "after_work"),
    (r"после\s+перел[её]та|после\s+болезни|после\s+массажа|после\s+бессонной\s+ночи|после\s+стресса|после\s+при[её]ма", "recovery"),
]


PARTY_SIZE_PATTERNS: list[tuple[str, object]] = [
    (r"на двоих|вдвоём|вдвоем|на 2\b", lambda m: 2),
    (r"на троих|втроём|втроем|на 3\b", lambda m: 3),
    (r"на четверых|на 4[хь]?\b|на 4-?х", lambda m: 4),
    (r"с\s+женой|с\s+мужем|с\s+девушкой|с\s+парнем|с\s+возлюбленн\w*", lambda m: 2),
    (r"на (\d+)\s*(?:человек|персон|гостей|чел)", lambda m: int(m.group(1))),
    (r"большая компания|много людей", lambda m: 10),
]


GOAL_RULES: list[tuple[str, str]] = [
    (r"полегче|л[её]гк\w*|щадящ\w*|без\s+тяжест|без\s+перегруза|не\s+клонить\s+в\s+сон|без\s+ощущени\w*\s+переедан|ком[ае]", "light"),
    (r"сытн\w*|наесться|плотн\w*|нормальн\w*\s+сытост", "filling"),
    (r"белк\w*|протеин|high\s*protein|protein-first|protein", "high_protein"),
    (r"без\s+сахара|low\s*sugar|сахар\w*\s+под\s+контрол|без\s+скачк\w*\s+сахар|не\s+сладк\w*|hidden\s+sugar|по\s+сахару", "low_sugar"),
    (r"low\s*carb|низкоуглевод|без\s+быстрых\s+углевод|контрол\w*\s+углевод|не\s+на\s+крахмал", "low_carb"),
    (r"полезн\w*|пп\b|здоров\w*", "healthy"),
    (r"восстанов|комфорт|comfort|нейтральн\w*\s+по\s+самочувств|после\s+стресса|после\s+болезни|после\s+перел[её]та|после\s+бессонной\s+ночи", "comfort"),
    (r"безопасн\w*|safe\s*mode|только\s+уверенн\w*|high\s+confidence|строг\w*\s+фильтр|данные\s+должны\s+быть\s+точн", "safe"),
    (r"быстро|без\s+очеред|самый\s+быстр|не\s+опоздать|готов\w*\s+сразу|отдают\s+почти\s+сразу|без\s+ожидани\w*\s+официант|успеть\s+поесть|без\s+лишнего\s+выбора|фастфуд|fast\s*food|стрит\s*фуд", "fast"),
    (r"тихо|без\s+шума|без\s+громк\w*\s+музык|спокойн\w*\s+для\s+разговор", "quiet"),
    (r"атмосфер|романтич|красиво|статусн", "atmosphere"),
]


CUISINE_RULES: list[tuple[str, str]] = [
    (r"итальян|пицц|паст", "italian"),
    (r"японск\w*\s+кухн|япон|суши|ролл\w*|рамен", "japanese"),
    (r"грузин|хачапур|хинкал", "georgian"),
    (r"азиат", "asian"),
    (r"китай|вок|дим[-\s]?сам", "chinese"),
    (r"корей", "korean"),
    (r"тайск|том[-\s]?ям", "thai"),
    (r"вьет", "vietnamese"),
    (r"кавказ|шашлы[кч]|мангал|люля|хаш", "caucasian"),
    (r"узбек|плов", "uzbek"),
    (r"мексикан|бурит|тако", "mexican"),
    (r"ближневосточ|хумус|пита", "middle_eastern"),
    (r"французск|круассан", "french"),
    (r"американск|бургер", "american"),
    (r"индийск|карри", "indian"),
    (r"русск|борщ|пельмен", "russian"),
    (r"европейск|домашн\w*\s+европ", "european"),
    (r"боулы?\s+или\s+что[-\s]?то\s+в\s+этом\s+духе", "healthy_bowls"),
]


DISH_RULES: list[tuple[str, str]] = [
    (r"чизбургер", "cheeseburger"),
    (r"бургер", "burger"),
    (r"пицц", "pizza"),
    (r"паст", "pasta"),
    (r"суши\s+сет|суши|ролл", "sushi"),
    (r"рамен", "ramen"),
    (r"том\s*ям", "tom_yum"),
    (r"стейк", "steak"),
    (r"шаурм", "shawarma"),
    (r"боул", "bowl"),
    (r"поке", "poke"),
    (r"салат", "salad"),
    (r"суп|фо|pho|мисо[-\s]?суп", "soup"),
    (r"смузи|smoothie", "smoothie"),
    (r"капучино|латте|американо|эспрессо|раф\s+кофе|флэт\s+уайт", "coffee"),
    (r"омлет", "omelet"),
    (r"сырник", "syrniki"),
    (r"гречк", "buckwheat"),
    (r"котлет\w*\s+с\s+пюр", "cutlet_mash"),
    (r"удон|лапш", "noodle"),
    (r"шакшук", "shakshuka"),
    (r"кебаб|шашлы[кч]", "kebab"),
    (r"хумус", "hummus"),
    (r"борщ", "borscht"),
    (r"пельмен", "pelmeni"),
    (r"блин|блинчик", "blini"),
    (r"харчо", "kharcho"),
    (r"оливье", "olivier"),
    (r"окрошк", "okroshka"),
]

# Dish types that form a "full meal" when mentioned together (2+ distinct types = multi-course)
_MULTI_COURSE_DISHES = {"salad", "soup", "omelet", "buckwheat", "cutlet_mash", "noodle",
                        "shakshuka", "borscht", "pelmeni", "blini", "kharcho", "okroshka"}


FAMILIARITY_RULES: list[tuple[str, str]] = [
    (r"нов\w*\s+мест|открыть\s+что[-\s]?то\s+нов\w*|новый\s+вариант|хотя\s+бы\s+один\s+вариант\s+будет\s+нов", "prefer_new"),
    (r"как\s+обычно|проверенн\w*|привычн\w*|надежн\w*|проверенное\s+место|без\s+эксперимент", "prefer_familiar"),
    (r"доверяю|trust|самый\s+над[её]жн\w*\s+вариант", "trust"),
]


INTENT_CONSUMPTION_RULES: list[tuple[str, str]] = [
    # More specific patterns first — drink/dessert-only before coffee_and_food
    (r"только\s+(?:кофе|капучино|американо|латте|эспрессо)|просто\s+(?:напиток|кофе)|только\s+выпить", "drink_only"),
    (r"только\s+десерт|тортик\b|пирожн\w*\s+только|сладкое\s+только|только\s+сладк", "dessert_only"),
    # coffee_and_food: кофе + еда вместе, за кофе, попить кофе и поесть
    (r"кофе\s+(?:с|и)\s+|(?:с|и)\s+кофе\b|попить\s+кофе|за\s+кофе|кофе\s+и\s+поесть|кофе\s+с\s+чем[-\s]?нибудь", "coffee_and_food"),
    # breakfast before lunch/dinner/snack (more specific time keywords)
    (r"завтрак|с\s+утра\b|утром\s+поесть|после\s+сна|бранч|brunch", "breakfast"),
    # lunch: пообедать, на обед, бизнес-ланч, ланч, в обед, днём поесть
    (r"пообедать|на\s+обед\b|бизнес[-\s]?ланч|ланч\b|в\s+обед\b|дн[её]м\s+поесть", "lunch"),
    # dinner: поужинать, на ужин, вечером поесть
    (r"поужинать|на\s+ужин\b|вечером\s+поесть", "dinner"),
    # light_meal before snack (overlapping — "лёгкий" is more specific than "перекус")
    (r"что[-\s]?то\s+л[её]гк\w*|л[её]гк\w*\s+(?:еда|перекус|блюд)|немного\s+поесть|не\s+голод\w*|чуть\s+поесть|немного\s+съесть|что[-\s]?нибудь\s+лёгк", "light_meal"),
    # snack: снэк, перекус, что-то небольшое, быстро перекусить
    (r"снэк|snack|перекусить|перекус\b|что[-\s]?то\s+небольшое|быстро\s+перекусить", "snack"),
    # full_meal: обедать/ужинать (verb forms), полноценный обед/ужин
    (r"обедать|ужинать|полноценн\w*\s+(?:обед|ужин|поесть|еду?)|нормальн\w*\s+поесть|хорошо\s+поесть|плотно\s+поесть|наесться|сытно\s+поесть", "full_meal"),
]


CLARIFY_PATTERNS: list[tuple[str, str]] = [
    (r"аллергия.*наверн", "hard_or_soft"),
    (r"нов\w*.*привычн|привычн.*нов\w*", "familiar_vs_new"),
    (r"л[её]гк\w*.*сытн|сытн.*л[её]гк", "light_vs_satiety"),
    (r"бюджет\s+не\s+важен.*недорог|недорог.*бюджет\s+не\s+важен", "budget_priority"),
    (r"завтрак.*ужин|ужин.*завтрак", "time_of_day"),
    (r"\bофис\w*\b.*\bдом\w*\b|\bдом\w*\b.*\bофис\w*\b", "anchor"),
    (r"рядом.*проехать|проехать.*рядом", "travel_tolerance"),
    (r"без\s+сахара.*десерт|десерт.*без\s+сахара", "strictness"),
    (r"без\s+глютен.*если\s+это\s+не\s+сложно|если\s+это\s+не\s+сложно.*без\s+глютен", "hard_or_soft"),
    (r"что[-\s]?нибудь\s+нормальн", "missing_core_fields"),
    (r"точно\s+понрав", "criteria_required"),
    (r"^(?:подбери|найди|покажи)?\s*рядом\s*$", "goal_required"),
    (r"как\s+обычно.*не\s+как\s+обычно", "explore_degree"),
    (r"для\s+встречи.*или\s+может\s+просто\s+быстро", "occasion"),
    (r"мясо,\s*рыбу\s+и\s+яйц\w*\s+не\s+хочу", "allowed_protein_sources"),
    (r"safe\s*mode.*не\s+сужал|safe\s*mode.*сильно\s+сужал", "risk_tolerance"),
    (r"быстро.*не\s+хочу\s+никак\w*\s+быстр\w*\s+мест", "what_fast_means"),
    (r"полезн\w*.*паст", "health_vs_craving"),
    (r"на\s+двоих\s+или\s+на\s+одного", "budget_scope"),
    (r"реб[её]нка\s+с\s+нами\s+не\s+будет", "actual_party"),
    (r"полезно,\s*но\s+можно\s+и\s+пасту", "health_vs_craving"),
    (r"вкусно\s+и\s+полезно,\s*но\s+быстро\s+и\s+атмосферно", "priority_tradeoff"),
    (r"безопасн\w*.*интересн|интересн.*безопасн", "safety_vs_explore"),
    (r"тихо,\s*но\s+чтобы\s+было\s+живо", "noise_tolerance"),
    (r"недорого,\s*но\s+на\s+свидан", "budget_floor"),
    (r"сделай\s+идеально", "missing_core_fields"),
    (r"hidden\s+sugar|по\s+сахару|если\s+данные\s+неясны|если\s+данные\s+не\s+ясны", "medical_or_soft"),
]


TYPE_SPECIFIC_CLARIFY_PATTERNS: list[tuple[str, str]] = [
    (r"перекр[её]стн\w*\s+контакт", "cross_contact"),
    (r"какая\s+аллерг|какой\s+именно\s+аллерген|какой\s+hard", "which_allergy"),
    (r"delivery.*dine|dine.*delivery", "format_priority"),
    (r"конкретн\w*\s+блюд\w*", "which_dish"),
    (r"после\s+болезни|плох\w*\s+самочувств|избегай\s+медицин|avoid\s+medical", "avoid_medical_claim"),
    (r"состав\s+понятен", "which_allergy"),
    (r"сильн\w*\s+безопасн\w*\s+вариант\w*\s+нет", "which_hard"),
]


PARTY_PATTERNS: list[tuple[str, int]] = [
    (r"на\s+двоих|для\s+двоих", 2),
    (r"на\s+троих|для\s+троих|втро[её]м", 3),
    (r"на\s+четверых|для\s+четверых|вчетвером", 4),
    (r"двое\s+детей", 4),
]


PRIMARY_GOAL_PRIORITY: tuple[str, ...] = (
    "safe",
    "fast",
    "high_protein",
    "low_sugar",
    "low_carb",
    "light",
    "filling",
    "healthy",
    "comfort",
    "quiet",
    "atmosphere",
)


HARD_CONTEXT_PATTERNS: tuple[str, ...] = (
    r"аллерги",
    r"непереносим",
    r"ж[её]стк",
    r"критич",
    r"безопасн",
    r"по\s+аллергенам",
    r"safe\s*mode",
    r"только\s+уверенн",
    r"high\s+confidence",
    r"строг\w*\s+фильтр",
    r"данные\s+должны\s+быть\s+точн",
    r"low\s+confidence",
    r"без\s+риска",
    r"скрыт",
    r"перекр[её]стн",
    r"severe\s+intolerance",
    r"лучше\s+меньше,\s*но\s+над[её]жнее",
    r"состав\s+понятен",
    r"\bнельзя\b",
)


FAST_INTENT_PATTERNS: tuple[str, ...] = (
    r"быстро",
    r"срочно",
    r"между\s+встреч",
    r"не\s+опоздать",
    r"без\s+очеред",
    r"вернуться",
    r"по\s+дороге",
    r"готов\w*\s+сразу",
    r"отдают\s+почти\s+сразу",
    r"без\s+ожидани\w*\s+официант",
    r"успеть\s+поесть",
    r"без\s+лишнего\s+выбора",
)


BUDGET_STRICT_PATTERNS: tuple[str, ...] = (
    r"до\s*\d{3,5}",
    r"в\s+ж[её]стк\w*\s+лимит",
    r"выше\s+нельзя",
    r"не\s+выйти\s+за\s+лимит",
    r"без\s+сюрпризов\s+по\s+чеку",
    r"оба\s+рекомендуем\w*\s+набора",
)


RECOVERY_PATTERNS: tuple[str, ...] = (
    r"восстанов",
    r"после\s+плох\w*\s+самочувств",
    r"после\s+болезни",
    r"после\s+перел[её]та",
    r"после\s+бессонной\s+ночи",
    r"после\s+стресса",
    r"после\s+массажа",
    r"после\s+прогулки\s+на\s+холоде",
    r"комфорт",
    r"comfort",
    r"щадящ",
)


_BODY_STATE_KEYWORDS: dict[str, list[str]] = {
    "recovery": [
        "поправляюсь", "болею", "после болезни", "плохо себя чувствую",
        "не здоров", "желудок", "расстройство", "похмелье", "тяжело",
        "слабость", "нет сил", "не могу есть тяжёлое",
    ],
    "post_workout": [
        "после тренировки", "после спортзала", "после зала", "после пробежки",
        "после workout", "нужен белок", "восстановление после",
    ],
    "tired": [
        "устал", "устала", "нет энергии", "нужно взбодриться",
        "хочу сил", "комфортная еда", "comfort food",
    ],
}


_SOFT_EXCLUSION_PATTERNS: list[tuple[str, bool]] = [
    (r"не\s+люблю\s+(\w+)", True),
    (r"не\s+хочу\s+(\w+)", True),
    (r"стараюсь\s+без\s+(\w+)", True),
    (r"по\s+возможности\s+без\s+(\w+)", True),
    (r"желательно\s+без\s+(\w+)", True),
    (r"сегодня\s+не\s+хочу\s+(\w+)", True),
    (r"не\s+очень\s+люблю\s+(\w+)", True),
]


AMBIGUOUS_CLARIFY_FLAGS: set[str] = {
    "hard_or_soft",
    "familiar_vs_new",
    "budget_priority",
    "time_of_day",
    "anchor",
    "travel_tolerance",
    "strictness",
    "missing_core_fields",
    "criteria_required",
    "goal_required",
    "explore_degree",
    "occasion",
    "allowed_protein_sources",
    "risk_tolerance",
    "what_fast_means",
    "health_vs_craving",
    "budget_scope",
    "actual_party",
    "priority_tradeoff",
    "safety_vs_explore",
    "noise_tolerance",
    "budget_floor",
}


_AI_PARSE_PROMPT = """Analyze this food request and extract structured fields.
Return ONLY valid JSON matching this schema (use null for unknown fields):
{
  "time_budget_min": <int or null>,
  "budget_limit_rub": <int or null>,
  "budget_scope": <"per_person"|"total"|"per_option"|"unknown"|null>,
  "occasion_type": <string or null>,
  "service_mode": <"dine_in"|"delivery"|"takeaway"|null>,
  "goal_tags": [<list of goal tags>],
  "party_size": <int or null>,
  "soft_exclusions": [<canonical restrictions or soft exclusions>],
  "anchor_type": <"home"|"office"|"metro"|"route"|null>,
  "familiarity_bias": <"prefer_new"|"prefer_familiar"|"trust"|null>
}

RULES:
- Do NOT set hard allergens — only explicit user text can do that
- Do NOT guess budget, location, or party size
- Use canonical restriction keys like no_dairy, no_gluten, no_nuts
- Return only the JSON object, no commentary

Request: """


def _append_unique(values: list[str], value: str | None) -> bool:
    if value and value not in values:
        values.append(value)
        return True
    return False


def _set_primary_goal(req: RecommendationRequest) -> None:
    for goal in PRIMARY_GOAL_PRIORITY:
        if goal in req.goal_tags:
            req.goal_type = goal
            return
    req.goal_type = req.goal_tags[0] if req.goal_tags else None


def _merge_soft(req: RecommendationRequest, value: str | None) -> bool:
    canonical = canonicalize_restriction(value) if value else value
    if canonical in req.hard_allergens:
        return False
    return _append_unique(req.soft_exclusions, canonical)


def _merge_hard(req: RecommendationRequest, value: str | None) -> bool:
    canonical = canonicalize_restriction(value)
    if canonical is None:
        return False
    if canonical in req.soft_exclusions:
        req.soft_exclusions.remove(canonical)
    return _append_unique(req.hard_allergens, canonical)


async def _ai_parse(query_text: str, req: RecommendationRequest) -> dict:
    """Call Claude as last resort. Returns partial dict to merge into req."""
    import asyncio as _asyncio
    try:
        from bot.services.claude_client import get_recommendation

        # AC-10: enforce timeout to avoid hanging
        response = await _asyncio.wait_for(
            get_recommendation(
                system_prompt="You are a food request parser. Return only valid JSON.",
                user_context=_AI_PARSE_PROMPT + query_text,
            ),
            timeout=8.0,
        )
        text = (response or "").strip()

        # Extract JSON from markdown code block if present
        if "```" in text:
            for part in text.split("```"):
                part = part.strip().lstrip("json").strip()
                try:
                    result = _json.loads(part)
                    if isinstance(result, dict):
                        return result
                except Exception:
                    continue

        result = _json.loads(text)
        if not isinstance(result, dict):
            logger.warning("AI parse returned non-dict: %s", type(result))
            return {}
        return result

    except _asyncio.TimeoutError:
        logger.warning("AI parse timeout (>8s) — falling back to rule-based")
        req.parser_level_used = "rule_based"
        return {}
    except Exception as e:
        logger.warning("AI parse failed: %s", e)
        return {}


def _count_signals(req: RecommendationRequest) -> int:
    count = 0
    for field_name in (
        "time_budget_min",
        "budget_limit_rub",
        "occasion_type",
        "service_mode",
        "anchor_type",
        "cuisine_bias",
        "exact_dish",
        "familiarity_bias",
    ):
        if getattr(req, field_name) is not None:
            count += 1
    if req.goal_tags:
        count += 1
    if req.party_size is not None:
        count += 1
    if req.soft_exclusions:
        count += 1
    if req.hard_allergens:
        count += 2  # explicit allergen signal is strong — counts double
    if req.intent_consumption is not None:
        count += 1
    return count


def _has_any(text: str, patterns: tuple[str, ...] | list[str]) -> bool:
    return any(re.search(pattern, text) for pattern in patterns)


def _parse_contextual_restrictions(text: str, req: RecommendationRequest) -> int:
    signals = 0
    hard_context = _has_any(text, HARD_CONTEXT_PATTERNS)
    explicit_soft_context = bool(re.search(r"не\s+аллерги|если\s+это\s+не\s+сложно", text))
    person_scoped_prefix = r"(?:мне|ему|ей|одному|одна|одной|второму|третьему|обоим)[^,.]{0,24}(?:без|нельзя)[^,.]{0,18}"

    for ingredient_pattern, restriction in HARD_RESTRICTION_INGREDIENTS:
        if not re.search(ingredient_pattern, text):
            continue
        if restriction in {"no_eggs", "no_gluten", "no_nuts", "no_fish", "no_seafood", "no_soy", "no_sesame", "no_celery"}:
            if re.search(person_scoped_prefix + ingredient_pattern, text):
                signals += int(_merge_hard(req, restriction))
                continue
        if restriction == "no_gluten" and re.search(r"\bбез\s+глютен", text) and not explicit_soft_context:
            signals += int(_merge_hard(req, restriction))
            continue
        if explicit_soft_context:
            signals += int(_merge_soft(req, restriction))
            continue
        if hard_context:
            signals += int(_merge_hard(req, restriction))

    return signals


def _parse_budget_scope(text: str) -> str | None:
    if re.search(r"на\s+человека|pp\b|per\s*person", text):
        return "per_person"
    if re.search(r"на\s+двоих|на\s+троих|на\s+всех|вместе", text):
        return "total"
    if re.search(r"по\s+варианту|за\s+вариант|оба\s+вариант|оба\s+рекомендуем\w*\s+набора", text):
        return "per_option"
    if re.search(r"вариант\s+будет\s+до\s*\d{3,5}.*до\s*\d{3,5}", text):
        return "per_option"
    if "бюджет" in text or "до " in text:
        return "per_person"
    return None


def _parse_party_size(text: str) -> int | None:
    for pattern, size in PARTY_PATTERNS:
        if re.search(pattern, text):
            return size
    if re.search(r"с\s+дет", text):
        return 3
    if re.search(r"команд|компани|коллег", text):
        return 4
    return None


def _parse_anchor(text: str, req: RecommendationRequest) -> int:
    signals = 0
    for pattern, anchor_type, source in ANCHOR_RULES:
        if re.search(pattern, text):
            if req.anchor_type in {None, "current"}:
                req.anchor_type = anchor_type
                req.location_source = source
                signals += 1
            break
    return signals


def _is_negated_match(text: str, start: int) -> bool:
    window = text[max(0, start - 24):start]
    return bool(
        re.search(
            r"(?:не|без)\s*(?:[а-яёa-z-]+)?\s*$|не\s+надо\s+ждать\s*$|не\s+нужн\w*\s*$|кроме\s*$",
            window,
        )
    )


def _parse_service_mode(text: str, req: RecommendationRequest) -> int:
    signals = 0
    required_modes: list[str] = []
    for pattern, mode, strength in SERVICE_MODE_RULES:
        match = re.search(pattern, text)
        if match:
            if mode == "delivery" and _is_negated_match(text, match.start()):
                continue
            if strength == "required":
                if mode not in required_modes:
                    required_modes.append(mode)
                if req.service_mode_required is None:
                    req.service_mode_required = mode
                    req.service_mode = mode
                    signals += 1
            elif strength == "preferred" and req.service_mode_preferred is None:
                req.service_mode_preferred = mode
                if req.service_mode is None:
                    req.service_mode = mode
                signals += 1
    if len(required_modes) > 1:
        _append_unique(req.clarify_flags, "format_priority")
    return signals


def _is_negated_dish_match(text: str, start: int) -> bool:
    return _is_negated_match(text, start)


def _parse_exact_dish(text: str, req: RecommendationRequest) -> int:
    # Collect all non-negated dish type matches
    matched_dishes: list[str] = []
    for pattern, dish in DISH_RULES:
        match = re.search(pattern, text)
        if match:
            if _is_negated_dish_match(text, match.start()):
                continue
            if "в этом духе" in text and dish == "bowl":
                continue
            if dish not in matched_dishes:
                matched_dishes.append(dish)

    if not matched_dishes:
        return 0

    # 2+ distinct multi-course types → full meal request, not a single dish search
    multi_course_hits = [d for d in matched_dishes if d in _MULTI_COURSE_DISHES]
    if len(multi_course_hits) >= 2:
        if req.intent_consumption is None:
            req.intent_consumption = "full_meal"
        return 1  # signal found (raises confidence) but exact_dish stays None

    # Single dish match → set exact_dish as before
    if req.exact_dish is None:
        req.exact_dish = matched_dishes[0]
    return 1


def _parse_cuisine(text: str, req: RecommendationRequest) -> int:
    for pattern, cuisine in CUISINE_RULES:
        if re.search(pattern, text):
            if req.cuisine_bias is None:
                req.cuisine_bias = cuisine
                return 1
            break
    return 0


def _is_group_compromise(text: str, req: RecommendationRequest) -> bool:
    if (req.party_size or 1) < 2 and not re.search(r"на\s+двоих|на\s+троих|на\s+четверых|команд|компани", text):
        return False
    return bool(
        re.search(
            r"один|одна|одному|второй|второму|третий|третьему|мне\b|ему\b|ей\b|обоим|партн[её]р|другому|дво[её]|детям|взрослым|остальны|компромисс|всем",
            text,
        )
    )


def _compound_axes(req: RecommendationRequest) -> int:
    axes = 0
    if req.budget_limit_rub is not None:
        axes += 1
    if req.hard_allergens or req.soft_exclusions:
        axes += 1
    if req.service_mode_required is not None:
        axes += 1
    if req.familiarity_bias is not None:
        axes += 1
    if req.anchor_type not in {None, "current"}:
        axes += 1
    if req.occasion_type in {"meeting", "date", "family", "pair", "friends"}:
        axes += 1
    major_goals = {"fast", "high_protein", "light", "low_sugar", "low_carb", "quiet", "atmosphere", "comfort", "safe"}
    goal_count = len(set(req.goal_tags) & major_goals)
    if goal_count >= 1:
        axes += 1
    if goal_count >= 2:
        axes += 1
    return axes


def _is_ambiguous_request(text: str, req: RecommendationRequest) -> bool:
    if set(req.clarify_flags) & AMBIGUOUS_CLARIFY_FLAGS:
        return True
    if re.fullmatch(r"(?:хочу|ищу|подбери)?\s*(?:что[-\s]?нибудь\s+нормальн|рядом)", text.strip()):
        return True
    if _count_signals(req) < 3 and not any(
        (
            req.goal_tags,
            req.soft_exclusions,
            req.hard_allergens,
            req.cuisine_bias,
            req.exact_dish,
            req.budget_limit_rub,
            req.time_budget_min,
            req.service_mode_required,
            req.anchor_type not in {None, "current"},
            req.occasion_type,
        )
    ):
        return True
    return False


def _detect_request_family(req: RecommendationRequest) -> str | None:
    text = (req.query_text or "").lower()
    blocking_ambiguity = {"safety_vs_explore", "risk_tolerance"}
    if set(req.clarify_flags) & blocking_ambiguity:
        return "T20"
    if (
        "light_vs_satiety" in req.clarify_flags
        and req.budget_scope != "per_option"
        and not re.search(r"\bоба\b|\bоба\b|\bмне\b.*\bему\b|\bему\b.*\bмне\b", text)
    ):
        return "T20"
    if req.hard_allergens or "safe" in req.goal_tags or re.search(r"safe\s*mode|состав\s+понятен", text) or (
        re.search(r"аллерги", text) and not re.search(r"не\s+аллерги", text)
    ):
        return "T04"
    if _is_ambiguous_request(text, req):
        return "T20"
    if req.occasion_type == "recovery" or _has_any(text, RECOVERY_PATTERNS):
        return "T18"
    if _compound_axes(req) >= 4 and (
        req.anchor_type not in {None, "current"}
        or req.hard_allergens
        or req.soft_exclusions
        or req.familiarity_bias
        or req.service_mode_required
        or len(set(req.goal_tags) & {"high_protein", "light", "low_sugar", "low_carb", "quiet", "atmosphere", "fast"}) >= 2
    ):
        return "T19"
    # T10 before T13: meeting/quiet context wins over group_compromise
    if req.occasion_type == "meeting" or "quiet" in req.goal_tags:
        return "T10"
    if req.occasion_type in ("date", "pair") or "atmosphere" in req.goal_tags:
        return "T11"
    # Social meal: any occasion with 2+ people (couple/pair implied by party_size)
    if (req.party_size or 1) == 2 and req.occasion_type in ("breakfast", "lunch", "dinner", "after_work", None):
        return "T11"
    if req.occasion_type == "family":
        return "T12"
    # T13: large group (8+) or celebration or explicit group compromise
    if (req.party_size or 0) >= 8 or req.occasion_type == "celebration":
        return "T13"
    if _is_group_compromise(text, req):
        return "T13"
    if req.familiarity_bias:
        return "T16"
    if req.exact_dish:
        return "T15"
    if req.cuisine_bias:
        return "T14"
    if "low_sugar" in req.goal_tags or "low_carb" in req.goal_tags:
        return "T07"
    if "high_protein" in req.goal_tags:
        return "T05"
    if "light" in req.goal_tags:
        return "T06"
    # T01 before T02: explicit fast/fastfood intent takes priority over budget-only classification
    if "fast" in req.goal_tags or (req.time_budget_min is not None and (req.time_budget_min <= 15 or _has_any(text, FAST_INTENT_PATTERNS))):
        return "T01"
    if req.budget_limit_rub is not None and (_has_any(text, BUDGET_STRICT_PATTERNS) or "budget" in text or "бюджет" in text):
        return "T02"
    if req.service_mode_required:
        return "T08"
    if req.anchor_type not in {None, "current"}:
        return "T09"
    if req.soft_exclusions:
        return "T03"
    if req.occasion_type in {"breakfast", "coffee", "lunch", "dinner"}:
        return "T17"
    if req.budget_limit_rub is not None:
        return "T02"
    if "fast" in req.goal_tags or req.time_budget_min is not None:
        return "T01"
    return None


def _detect_time_context(query: str) -> tuple[str | None, str | None]:
    """Return (intent_consumption, request_family) from time keywords or current time.

    T17: Time-of-day detection — explicit keywords take priority over clock inference.
    """
    q = query.lower()

    # Explicit keywords take priority
    if any(k in q for k in ["завтрак", "утром", "с утра", "бранч", "brunch"]):
        return "breakfast", "T17"
    if any(k in q for k in ["обед", "ланч", "бизнес-ланч", "lunch"]):
        return "lunch", "T17"
    if any(k in q for k in ["поздний ужин", "поздно вечером", "ночью"]):
        return "late_dinner", "T17"
    if any(k in q for k in ["ужин", "вечером", "dinner"]):
        return "dinner", "T17"
    if any(k in q for k in ["кофе с", "кофе и", "кофе плюс"]):
        return "coffee_and_food", None

    # If no explicit keyword — infer from current time (no request_family override)
    hour = datetime.datetime.now().hour
    if 6 <= hour < 11:
        return "breakfast", None   # Morning — suggest breakfast context
    if 11 <= hour < 15:
        return "lunch", None       # Noon — lunch context
    if 18 <= hour < 22:
        return "dinner", None      # Evening — dinner context

    return None, None


def _parse_text(text: str, req: RecommendationRequest) -> int:
    signals = 0
    t = text.lower()

    for pattern, severity, restriction in RESTRICTION_RULES:
        if re.search(pattern, t):
            if severity == "hard":
                signals += int(_merge_hard(req, restriction))
            else:
                signals += int(_merge_soft(req, restriction))

    signals += _parse_contextual_restrictions(t, req)

    for pattern, soft_value in SOFT_EXCLUSION_RULES:
        if re.search(pattern, t):
            signals += int(_merge_soft(req, soft_value))

    if req.budget_limit_rub is None:
        for pattern, extractor, strict in BUDGET_PATTERNS:
            m = re.search(pattern, t)
            if m:
                if extractor is None:
                    # explicit "no limit" pattern — leave budget_limit_rub as None and stop
                    break
                req.budget_limit_rub = extractor(m)
                req.budget_scope = req.budget_scope or _parse_budget_scope(t) or "per_person"
                if strict or _has_any(t, BUDGET_STRICT_PATTERNS):
                    req.budget_strict = True
                signals += 1
                break
    elif req.budget_scope is None:
        req.budget_scope = _parse_budget_scope(t) or "per_person"

    if req.time_budget_min is None:
        for pattern, extractor in TIME_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.time_budget_min = extractor(m)
                signals += 1
                break

    signals += _parse_anchor(t, req)
    if re.search(r"\bрядом\b|\bпешком\b|в\s+радиусе", t) and req.anchor_type is None:
        req.anchor_type = "current"
        req.location_source = req.location_source or "query"
        signals += 1

    signals += _parse_service_mode(t, req)

    if req.occasion_type is None:
        for pattern, occasion in OCCASION_RULES:
            if re.search(pattern, t):
                req.occasion_type = occasion
                signals += 1
                break

    if req.party_size is None:
        for pattern, extractor in PARTY_SIZE_PATTERNS:
            m = re.search(pattern, t)
            if m:
                req.party_size = extractor(m)
                signals += 1
                break

    for pattern, goal in GOAL_RULES:
        if re.search(pattern, t):
            if _append_unique(req.goal_tags, goal):
                signals += 1

    signals += _parse_cuisine(t, req)
    signals += _parse_exact_dish(t, req)

    # T18: Body state detection
    for state, keywords in _BODY_STATE_KEYWORDS.items():
        if any(k in t for k in keywords):
            if state == "recovery":
                if _append_unique(req.goal_tags, "lighter"):
                    signals += 1
                _merge_soft(req, "low_spice")
            elif state == "post_workout":
                if _append_unique(req.goal_tags, "protein_first"):
                    signals += 1
                _append_unique(req.goal_tags, "post_workout")
            elif state == "tired":
                if _append_unique(req.goal_tags, "comfort_food"):
                    signals += 1
            break

    # T03: Generic soft exclusion patterns ("не хочу X", "не люблю X", etc.)
    for pattern, _ in _SOFT_EXCLUSION_PATTERNS:
        for m in re.finditer(pattern, t):
            ingredient = m.group(1)
            # Skip short stop-words and already-handled restriction nouns
            if len(ingredient) > 2 and not re.search(
                r"^(?:и|в|на|с|у|к|о|а|но|это|все|там|так|мне|ему|ей|нас|вас)$",
                ingredient,
            ):
                _merge_soft(req, ingredient)

    if req.party_size is None:
        party_size = _parse_party_size(t)
        if party_size is not None:
            req.party_size = party_size
            signals += 1

    for pattern, bias in FAMILIARITY_RULES:
        if re.search(pattern, t):
            if req.familiarity_bias is None:
                req.familiarity_bias = bias
                signals += 1
            break

    # intent_consumption — what kind of eating the user wants
    if req.intent_consumption is None:
        for pattern, intent in INTENT_CONSUMPTION_RULES:
            if re.search(pattern, t):
                req.intent_consumption = intent
                break

    # Propagate occasion_type → intent_consumption when explicit mealtime occasion is detected
    # but INTENT_CONSUMPTION_RULES did not fire (e.g. bare "обед" / "ужин" keyword)
    if req.intent_consumption is None and req.occasion_type in ("lunch",):
        req.intent_consumption = "lunch"
    if req.intent_consumption is None and req.occasion_type in ("dinner",):
        req.intent_consumption = "dinner"

    # T17: Time-of-day detection — fills intent_consumption and request_family if not yet set
    if req.intent_consumption is None:
        _tc_intent, _tc_family = _detect_time_context(text)
        if _tc_intent is not None:
            req.intent_consumption = _tc_intent
        # Only set request_family from time context if it's not already determined
        if _tc_family is not None and req.request_family is None:
            req.request_family = _tc_family
    elif req.intent_consumption in ("breakfast", "lunch", "dinner", "late_dinner"):
        # intent already set — promote to T17 if request_family is still empty
        if req.request_family is None:
            req.request_family = "T17"

    # Enrich goal_tags for T10/T11/T12/T13 based on explicit keywords
    if re.search(r"встреч\w*|деловой|коллег\w*|переговор|бизнес|инвестор|обсудить\s+проект|с\s+клиент", t):
        _append_unique(req.goal_tags, "meeting_safe")
        _append_unique(req.goal_tags, "quiet")
    if re.search(r"свидани|романтич|вдво[её]м|с\s+девушк|с\s+парн", t):
        _append_unique(req.goal_tags, "romantic")
        _append_unique(req.goal_tags, "atmosphere")
    if re.search(r"с\s+детьми|с\s+реб[её]нк|детск\w*\s+меню|детям|для\s+детей", t):
        _append_unique(req.goal_tags, "kid_safe")
    if re.search(r"компани\w*|нас\s+(?:несколько|много)|большая\s+компани|мы\s+группой|на\s+группу", t):
        _append_unique(req.goal_tags, "group_friendly")

    for pattern, clarify_flag in CLARIFY_PATTERNS:
        if re.search(pattern, t):
            _append_unique(req.clarify_flags, clarify_flag)

    for pattern, clarify_flag in TYPE_SPECIFIC_CLARIFY_PATTERNS:
        if re.search(pattern, t):
            _append_unique(req.clarify_flags, clarify_flag)

    if req.anchor_type == "route" and "anchor" in req.clarify_flags:
        req.clarify_flags.remove("anchor")
    if req.anchor_type == "office" and "anchor" in req.clarify_flags and re.search(r"не\s+рядом\s+с\s+дом", t):
        req.clarify_flags.remove("anchor")

    if re.search(r"delivery", t) and re.search(r"dine", t):
        _append_unique(req.clarify_flags, "format_priority")
    if re.search(r"или\s+может|или\s+просто", t):
        _append_unique(req.clarify_flags, "occasion")
    if re.search(r"если\s+данных\s+мало", t):
        _append_unique(req.clarify_flags, "avoid_medical_claim")
    if req.hard_allergens and (re.search(r"аллерги", t) or "safe" in req.goal_tags):
        _append_unique(req.clarify_flags, "cross_contact")
    if re.search(r"состав\s+понятен", t):
        _append_unique(req.clarify_flags, "which_allergy")
    if re.search(r"если\s+сильн\w*\s+безопасн\w*\s+вариант\w*\s+нет", t):
        _append_unique(req.clarify_flags, "which_hard")
    if re.search(r"если\s+данные\s+неясны|если\s+данные\s+не\s+ясны|предупреди", t) and "low_sugar" in req.goal_tags:
        _append_unique(req.clarify_flags, "medical_or_soft")
    if req.party_size and req.service_mode_required and re.search(r"одному|одна|второму|третьему|другому|мне\b|ему\b|ей\b", t):
        _append_unique(req.clarify_flags, "format_priority")

    if req.budget_limit_rub is not None and req.budget_scope is None:
        req.budget_scope = "per_person"

    if req.service_mode_required is None and req.service_mode_preferred is None:
        req.service_mode = None
    elif req.service_mode_required is not None:
        req.service_mode = req.service_mode_required
    elif req.service_mode_preferred is not None:
        req.service_mode = req.service_mode_preferred

    _set_primary_goal(req)
    req.request_family = _detect_request_family(req)
    return signals


def _merge_ai_result(req: RecommendationRequest, ai_result: dict) -> None:
    if req.time_budget_min is None and ai_result.get("time_budget_min") is not None:
        req.time_budget_min = ai_result["time_budget_min"]
    if req.budget_limit_rub is None and ai_result.get("budget_limit_rub") is not None:
        req.budget_limit_rub = ai_result["budget_limit_rub"]
    if req.budget_scope is None and ai_result.get("budget_scope") is not None:
        req.budget_scope = ai_result["budget_scope"]
    if req.occasion_type is None and ai_result.get("occasion_type") is not None:
        req.occasion_type = ai_result["occasion_type"]
    if req.service_mode_required is None and ai_result.get("service_mode") is not None:
        req.service_mode_required = ai_result["service_mode"]
        req.service_mode = ai_result["service_mode"]
    if req.party_size is None and ai_result.get("party_size") is not None:
        req.party_size = ai_result["party_size"]
    if req.anchor_type is None and ai_result.get("anchor_type") is not None:
        req.anchor_type = ai_result["anchor_type"]
        req.location_source = req.location_source or "ai"
    if req.familiarity_bias is None and ai_result.get("familiarity_bias") is not None:
        req.familiarity_bias = ai_result["familiarity_bias"]
    for exc in canonicalize_restrictions(ai_result.get("soft_exclusions") or []):
        _merge_soft(req, exc)
    for goal in ai_result.get("goal_tags") or []:
        _append_unique(req.goal_tags, goal)
    _set_primary_goal(req)
    req.request_family = _detect_request_family(req)


def _resolve_strictness_level(req: RecommendationRequest) -> str:
    """FR-4.2: determine restriction strictness level."""
    hard = req.hard_allergens or []
    goal_tags = req.goal_tags or []
    # Medical-grade: explicit allergy keyword or life-threatening allergens
    medical_allergens = {"no_nuts", "no_gluten", "no_sesame", "no_dairy", "no_eggs"}
    if any(r in medical_allergens for r in hard):
        if any(kw in (req.query_text or "").lower() for kw in ["аллерги", "непереносим", "нельзя", "опасно"]):
            return "hard_medical"
        return "hard_non_medical"
    if hard:
        return "hard_non_medical"
    if "safe" in goal_tags or req.request_family == "T04":
        return "safe_mode"
    if req.soft_exclusions:
        return "soft_preference"
    return "today_preference"


async def parse_request(
    query_text: Optional[str] = None,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    budget_max: Optional[int] = None,
    user_profile: Optional[dict] = None,
    clarifier_data: Optional[dict] = None,
) -> RecommendationRequest:
    req = RecommendationRequest(query_text=query_text)
    fallback_budget_max = budget_max

    if lat is not None and lon is not None:
        req.location = (lat, lon)
        req.location_source = "gps"

    if user_profile:
        profile_restrictions = user_profile.get("restrictions") or []
        if isinstance(profile_restrictions, str):
            try:
                profile_restrictions = json.loads(profile_restrictions)
            except Exception:
                profile_restrictions = []
        for restriction in canonicalize_restrictions(profile_restrictions):
            _merge_hard(req, restriction)

        if fallback_budget_max is None and user_profile.get("budget_max") is not None:
            fallback_budget_max = user_profile["budget_max"]

    if clarifier_data:
        if clarifier_data.get("occasion_type") is not None:
            req.occasion_type = clarifier_data["occasion_type"]
        if clarifier_data.get("service_mode") is not None:
            req.service_mode_required = clarifier_data["service_mode"]
            req.service_mode = clarifier_data["service_mode"]
        if clarifier_data.get("goal_type") is not None:
            _append_unique(req.goal_tags, clarifier_data["goal_type"])
            _set_primary_goal(req)
        if clarifier_data.get("party_size") is not None:
            req.party_size = clarifier_data["party_size"]
        if clarifier_data.get("anchor_type") is not None:
            req.anchor_type = clarifier_data["anchor_type"]
            req.location_source = "clarifier"

    signals = 0
    if query_text:
        signals = _parse_text(query_text, req)
        if signals > 0:
            req.parser_level_used = "rule_based"
            req.parser_confidence = min(0.96, 0.45 + signals * 0.08)

    if query_text and _count_signals(req) < 3:
        try:
            import config as _config

            if getattr(_config, "USE_AI_PARSER", True):
                ai_result = await _ai_parse(query_text, req)
                if ai_result:
                    # AC-10: validate AI result sanity before merging
                    _safe_keys = {
                        "budget_limit_rub", "occasion_type", "service_mode",
                        "cuisine_bias", "exact_dish", "party_size",
                        "hard_allergens", "goal_tags", "soft_exclusions",
                    }
                    ai_result = {k: v for k, v in ai_result.items() if k in _safe_keys}
                    _merge_ai_result(req, ai_result)
                    req.parser_level_used = "ai_fallback"
                    req.parser_confidence = max(req.parser_confidence, 0.7)
        except Exception as e:
            logger.warning(f"AI parser unavailable: {e}")

    _set_primary_goal(req)
    req.request_family = _detect_request_family(req)
    if req.budget_limit_rub is None and fallback_budget_max is not None:
        req.budget_limit_rub = fallback_budget_max
        req.budget_scope = req.budget_scope or "per_person"
        _set_primary_goal(req)
        req.request_family = _detect_request_family(req)
    if req.anchor_type is None and req.location is not None:
        req.anchor_type = "current"
    if req.location_source is None and req.location is not None:
        req.location_source = "gps"
    if req.location_source is None and req.anchor_type is not None:
        req.location_source = "query"
    req.strictness_level = _resolve_strictness_level(req)
    return req
