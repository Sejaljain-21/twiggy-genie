"""The words people use for food here, and plain(), which rewrites any message into one spelling.

To teach Twiggy a word, add it to a table. What a message means is worked out in reading.py.
"""

import re
import unicodedata
from collections.abc import Collection
from difflib import get_close_matches
from functools import lru_cache

CUISINES = ("South Indian", "North Indian", "Chinese", "Street Food", "Healthy", "Seafood", "Biryani", "Desserts")

DISH_NAMES = (
    "aloo paratha, bhel puri, butter chicken, chettinad chicken, chicken kathi roll, chilli paneer, chocolate brownie, "
    "chole bhature, crab masala, dabeli, dal makhani, egg biryani, egg fried rice, fish fry, fruit custard, "
    "grilled chicken bowl, gulab jamun, hyderabadi chicken biryani, idli sambar, jeera rice, kadai paneer, "
    "kung pao chicken, lemon rice, masala dosa, medu vada, millet khichdi, mutton biryani, mysore masala dosa, "
    "paneer biryani, paneer butter masala, paneer tikka salad, pani puri, pav bhaji, peanut chikki, prawn curry, "
    "quinoa salad, rasmalai, rava upma, rogan josh, schezwan fried rice, sprouts chaat, vada pav, veg dum biryani, "
    "veg hakka noodles, veg manchurian, veg thali"
).split(", ")
"""Every dish on the menus, without its size. A test compares this with the dataset."""

SIZES = frozenset({"regular", "large", "combo", "special"})
MENU_WORDS = SIZES | {"coastal"} | {word for name in DISH_NAMES for word in name.split()}

OTHER_FOOD = frozenset(
    """pizza burger pasta momo sushi sandwich fries shawarma kebab tandoori naan roti samosa lassi juice coffee
    tea chai soup wrap taco maggi poha rajma kheer jalebi halwa icecream cake uttapam appam kulcha tofu
    mushroom gobi palak bread pancake waffle falafel hummus steak ramen kachori dhokla raita papad pickle
    coke pepsi soda water milkshake smoothie omelette pulao korma vindaloo haleem nihari fondue lasagna
    risotto quesadilla burrito nachos wings nuggets donut pastry kulfi barfi ladoo pongal rasam parotta
    kofta bhindi baingan chapati tikki curd springroll sprite fanta limca thumsup beer wine whisky vodka rum
    mocktail sevenup chicken65 italian thai mexican korean japanese continental lebanese arabic american""".split()
)
"""Food that people ask for and no Twiggy menu has. Knowing the word lets us say so."""

VAGUE = frozenset(
    """something anything whatever food nice good tasty yummy delicious light hungry craving eat meal order
    treat pick choose decide surprise breakfast lunch dinner snack snacks party khana khane khilao kuch bhook
    halka""".split()
)
FILLER = frozenset(
    """a an the i i'm im i'd id i'll am we we're us me my our you your they them their he she his her it its
    it's this that these those there here who which what where when how why some any all both one ones other
    another else same each every is are was be been do does did done can could would will should may might must
    want wants wanted need needs get gets give gimme let let's lets have has had like love feel feeling please
    pls plz kindly thanks thank hi hello hey ok okay yes yeah no not and or but so if then than for of to in on
    at by with without from as about around up down out over under also too very really just only more most much
    many less least within maybe actually btw well now today tonight morning afternoon evening night time new
    usual last first second third find search looking look bring send make made put add remove keep swap replace
    change drop take delete instead come comes coming arrive arrives arriving deliver delivered delivery suggest
    recommend recommends recommended place places restaurant restaurants dish dishes item items thing things
    plate plates portion portions piece pieces box kind type style bit little big small fresh hot cold indian
    rated rating budget limit max price cost rupees minutes home office friend friends family kid kids son sons
    daughter daughters brother brothers sister sisters mother father parents colleagues cousins roommates guests wife
    husband mom dad people person genie twiggy mood spicier milder cheaper faster""".split()
)
HINGLISH = frozenset(
    """hai hain hoon ho ka ki ke ko se mein mujhe mera meri mere hum humein aap tum koi kuch kya kahan kab
    kaun kaisa kitna kitne kitni lagega lagegi lagenge der chahiye karo kar karna dedo dijiye bhej bhejo
    mangwa mangwao manga lao laga lagi lag rahi raha khilao khana dalna khata khati khate hata hatao hatado
    nikal nikalo rakho rakhna badal milega dono sab bas sirf tak andar kam zyada jagah liye aur bhi accha
    theek teekha meetha bina sasta jaldi sabse abhi aaj ji yaar bhai haan nahi mat wala wali wale yeh ye woh
    wo isko usko ise inhe ghar pehla doosra teesra ek teen chaar paanch panch chhe sau dedh dhai sadhe
    hazaar aadha aadhe""".split()
)
"""Any one of these, and the reply is in Hinglish."""

KINDS = frozenset("chicken mutton egg fish prawn crab paneer veg rogan".split())
"""Words that say which kind of a dish is meant: "chicken", after "Which biryani?", is chicken biryani."""

INGREDIENTS = KINDS | set(
    "peanut rice lemon chilli chocolate aloo jeera millet quinoa sprouts fruit masala dal chole".split()
)
"""Words in dish names that someone can also be allergic to. "Biryani" and "dosa" are only dishes."""


def is_a_dish(words: Collection[str]) -> bool:
    return any(set(words) <= set(name.split()) for name in DISH_NAMES)


SPELLINGS = {
    "biryani": "biriyani, briyani, biriani, biryaani, bryani, biryanis",
    "paneer": "panner, panneer, paneers, cottage cheese",
    "dosa": "dosas, dosai, dosha, dhosa, dose",
    "idli": "idlis, idly, idlies, idlys",
    "vada": "vadas, vadai, wada, wadas",
    "vada pav": "vadapav, vada pao, wada pav, vada paav",
    "pav bhaji": "pavbhaji, pao bhaji, paav bhaji",
    "pani puri": "panipuri, pani poori, golgappa, golgappe, gol gappa, gol gappe, puchka, phuchka, pani puris",
    "bhel puri": "bhelpuri, bhel poori",
    "puri": "poori, pooris, puris",
    "noodles": "noodle, chowmein, chow mein, chowmien, chowmin",
    "manchurian": "manchurians",
    "chole bhature": "chole bhatura, chola bhatura, chana bhatura, chole bhatoore, choley bhature, chole bhatoora",
    "bhature": "bhatura, bhaturas, bhatoora",
    "chole": "chhole, choley, chana",
    "aloo": "aalu, alu, potato, potatoes",
    "gulab jamun": "gulab jamuns, gulab jamoon, gulabjamun, gulab jamoons",
    "rasmalai": "ras malai, rasmalais, rasmalayi",
    "brownie": "brownies",
    "roll": "rolls, kathi rolls, frankie, frankies",
    "khichdi": "khichri, khichadi, kichdi, kichadi",
    "dal": "daal, dhal, dals",
    "chicken": "murgh, murg, murga, chickens, chiken, chikan",
    "mutton": "gosht, lamb",
    "prawn": "prawns, shrimp, shrimps, jhinga, jheenga",
    "crab": "crabs, kekda",
    "egg": "eggs, anda, ande",
    "fish": "machli, machhli, machhi, macchi, fishes",
    "rice": "chawal",
    "schezwan": "schezuan, szechuan, szechwan, sichuan, sezwan, shezwan",
    "chilli": "chili, chilly, chillies, chilies, chillis",
    "suji": "sooji",
    "paratha": "parathas, parantha, paranthas",
    "thali": "thalis, thaali",
    "salad": "salads",
    "curry": "curries",
    "sambar": "sambhar",
    "kadai": "kadhai, karahi, kadhi paneer",
    "peanut": "peanuts, pea nut, pea nuts, moongphali, mungfali, moongfali, mungphali, groundnut, groundnuts, "
    "ground nut, ground nuts, monkey nuts, singdana, sing dana, shengdana, peanut butter",
    "treenut": "tree nut, tree nuts, treenuts",
    "cashew": "cashewnut, cashewnuts, cashew nut, cashew nuts, cashews",
    "almond": "almond milk, almonds",
    "coconut": "coconut milk, coconuts",
    "oat": "oat milk, oats",
    "soy": "soy milk, soya milk, soy sauce, soya sauce",
    "soybean": "soybeans, soy bean, soy beans, soyabean, soyabeans, soya bean, soya beans, soja",
    "shellfish": "shell fish",
    "seafood": "sea food",
    "yogurt": "yoghurt, yogurts, yoghurts",
    "khoya": "khoa",
    "mayonnaise": "mayo",
    "celiac": "coeliac",
    "meat": "maas, maans",
    "jain": "jains",
    "nuts": "dry fruits, dry fruit, dryfruits, mewa, meva",
    "doodh": "dudh",
    "gehu": "gehun, gehoon",
    "dairy": "diary",
    "allergy": "elergy, ellergy, alargy, allerji, alerji",
    "allergic": "elergic, ellergic, alargic",
    "icecream": "ice cream, ice creams",
    "springroll": "spring roll, spring rolls",
    "chicken65": "chicken 65",
    "sevenup": "7 up, seven up",
    "thumsup": "thums up, thumbs up",
    "nahi": "nhi, nahin, nahii, naheen",
    "rehne": "rahne, rehane",
    "nonveg": "non veg, non vegetarian, non vegetarians, nonvegetarian, nonvegetarians, non vegetarion",
    "vegetarian": "vegetarians, veggie, shakahari, shakahaari",
    "eggetarian": "eggitarian, eggiterian",
    "teekha": "teekhi, teekhe, tikha, tikhi, tikhe, theekha, chatpata, masaledar, mirchi wala",
    "minutes": "minute, min, mins, minat, mnts",
    "sadhe": "saadhe, saade, sade",
    "hours": "hour, hr, hrs, ghanta, ghante, ghanton",
    "60 minutes": "saath minute, saath minutes, saath min, saath mins",
    "years": "yrs, yr, saal",
    "onion": "onions, pyaaz, pyaz, kanda",
    "garlic": "lehsun, lahsun",
    "dalna": "daal do, dal do, daal dijiye, daal dena, dal dena, daal dijiyega, daalna, daaldo",
    "ke andar": "k andar, ke under, ke ander, ke andr",
    "theek": "thik, teek, tik",
    "accha": "acha, achha, acchha",
    "kuch": "kuchh",
    "something else": "another dish, another item, one more dish, one more item, different dish, different item",
    "bhook": "bhookh, bhukh, bhuk",
    "2": "a couple of, couple of, a pair of",
    "chahiye": "chaiye, chahie, chaahiye, chahye",
    "sasta": "sasti, saste",
}
"""The spelling we use, and the other ways people write it."""

DEVANAGARI = {
    "haan": "हाँ हां", "ha": "हा", "ji": "जी", "nahi": "नहीं नही", "na": "ना न", "mat": "मत", "theek": "ठीक",
    "hai": "है हैं", "hoon": "हूँ हूं", "ho": "हो", "kar": "कर", "karo": "करो", "do": "दो", "de": "दे",
    "dijiye": "दीजिए दीजिये", "bhej": "भेज", "mangwa": "मंगवा मँगवा", "manga": "मंगा",
    "bhejo": "भेजो", "ok": "ओके", "chalega": "चलेगा", "bilkul": "बिल्कुल बिलकुल", "sahi": "सही", "band": "बंद बन्द",
    "yahi": "यही", "yeh": "यह ये", "rehne": "रहने", "jaane": "जाने", "chalo": "चलो", "le": "ले", "lo": "लो",
    "ruko": "रुको रुकिए", "baad": "बाद", "mein": "में", "main": "मैं", "mujhe": "मुझे", "hum": "हम",
    "hume": "हमें", "kuch": "कुछ", "chahiye": "चाहिए चाहिये", "khana": "खाना खाने", "khilao": "खिलाओ",
    "ka": "का", "ki": "की", "ke": "के", "ko": "को", "se": "से", "kam": "कम", "andar": "अंदर अन्दर",
    "tak": "तक", "upar": "ऊपर", "zyada": "ज्यादा ज़्यादा", "bina": "बिना", "allergy": "एलर्जी",
    "peanut": "मूंगफली मूँगफली मुंगफली मुँगफली पीनट", "milk": "दूध", "egg": "अंडा अंडे अण्डा अण्डे", "soya": "सोया",
    "nuts": "नट्स मेवा मेवे", "dairy": "डेयरी डेरी", "gluten": "ग्लूटेन", "maida": "मैदा", "meat": "मांस मीट",
    "khata": "खाता", "khati": "खाती", "khate": "खाते", "dalna": "डालना डालो", "mirchi": "मिर्ची मिर्च",
    "wheat": "गेहूं गेहूँ", "cashew": "काजू", "almond": "बादाम", "prawn": "झींगा", "fish": "मछली",
    "vegetarian": "शाकाहारी वेजिटेरियन वेजीटेरियन", "veg": "वेज", "nonveg": "नॉनवेज मांसाहारी", "non": "नॉन", "jain": "जैन",
    "vegan": "वीगन", "teekha": "तीखा तीखी तीखे मसालेदार", "meetha": "मीठा मिठाई", "halka": "हल्का",
    "paneer": "पनीर", "biryani": "बिरयानी बिरियानी", "chicken": "चिकन", "mutton": "मटन", "dosa": "डोसा",
    "masala": "मसाला", "mysore": "मैसूर", "idli": "इडली", "sambar": "सांभर", "vada": "वड़ा वडा",
    "pav": "पाव", "bhaji": "भाजी", "pani": "पानी", "puri": "पूरी पुरी", "bhel": "भेल",
    "samosa": "समोसा", "dal": "दाल", "makhani": "मखनी", "rice": "चावल राइस", "jeera": "जीरा",
    "roti": "रोटी", "naan": "नान", "aloo": "आलू", "paratha": "पराठा", "chole": "छोले",
    "bhature": "भटूरे", "noodles": "नूडल्स", "gulab": "गुलाब", "jamun": "जामुन", "rasmalai": "रसमलाई",
    "thali": "थाली", "chinese": "चाइनीज चाइनीज़", "south": "साउथ", "north": "नॉर्थ", "indian": "इंडियन",
    "minutes": "मिनट", "hours": "घंटे घंटा", "aadhe": "आधे आधा", "₹": "रुपये रुपए रूपये रुपया",
    "ek": "एक", "teen": "तीन", "chaar": "चार", "paanch": "पांच पाँच", "chhe": "छह छः", "saat": "सात",
    "aath": "आठ", "nau": "नौ", "das": "दस", "bees": "बीस", "sau": "सौ", "hazaar": "हजार हज़ार",
    "dedh": "डेढ़", "dhai": "ढाई", "sadhe": "साढ़े", "aur": "और", "bhi": "भी", "wala": "वाला वाली वाले",
    "jagah": "जगह", "hata": "हटा", "hatao": "हटाओ", "nikal": "निकाल", "cancel": "रद्द कैंसल कैंसिल",
    "order": "ऑर्डर आर्डर", "plate": "प्लेट", "log": "लोग लोगों", "liye": "लिए", "sasta": "सस्ता",
    "sabse": "सबसे", "accha": "अच्छा अच्छी", "jaldi": "जल्दी", "kya": "क्या", "kahan": "कहाँ कहां",
    "milega": "मिलेगा", "dikhao": "दिखाओ", "onion": "प्याज प्याज़", "garlic": "लहसुन", "abhi": "अभी",
    "kal": "कल", "aaj": "आज", "bas": "बस", "sirf": "सिर्फ सिर्फ़", "pakka": "पक्का",
    "butter": "बटर", "chettinad": "चेट्टीनाड चेट्टिनाड", "kathi": "काठी", "roll": "रोल", "chilli": "चिली",
    "chocolate": "चॉकलेट चाकलेट", "brownie": "ब्राउनी", "crab": "केकड़ा क्रैब", "dabeli": "दाबेली", "fried": "फ्राइड",
    "fry": "फ्राई", "fruit": "फ्रूट", "custard": "कस्टर्ड", "grilled": "ग्रिल्ड", "bowl": "बाउल",
    "hyderabadi": "हैदराबादी", "kadai": "कड़ाही कढ़ाही कड़ाई कढ़ाई", "kung": "कुंग", "pao": "पाओ", "lemon": "लेमन",
    "medu": "मेदु मेदू", "millet": "मिलेट", "khichdi": "खिचड़ी", "tikka": "टिक्का", "salad": "सलाद",
    "chikki": "चिक्की", "curry": "करी", "quinoa": "क्विनोआ", "rava": "रवा", "upma": "उपमा", "rogan": "रोगन",
    "josh": "जोश", "schezwan": "शेज़वान शेजवान", "sprouts": "स्प्राउट्स", "chaat": "चाट", "dum": "दम",
    "hakka": "हक्का", "manchurian": "मंचूरियन", "regular": "रेगुलर", "large": "लार्ज", "combo": "कॉम्बो",
    "special": "स्पेशल", "pizza": "पिज़्ज़ा पिज्जा पिज़्जा", "burger": "बर्गर", "momo": "मोमो मोमोज", "chai": "चाय",
    "coffee": "कॉफी कॉफ़ी", "lassi": "लस्सी", "raita": "रायता", "ghee": "घी", "curd": "दही", "walnut": "अखरोट",
    "pistachio": "पिस्ता", "til": "तिल", "daal": "डाल", "jod": "जोड़", "jodo": "जोड़ो", "bhook": "भूख भूखा भूखी",
    "lagi": "लगी", "cart": "कार्ट", "dikha": "दिखा", "khaali": "खाली", "badal": "बदल", "rakho": "रखो",
    "mera": "मेरा", "meri": "मेरी", "mere": "मेरे", "kab": "कब", "kitna": "कितना", "pehla": "पहला पहली",
    "doosra": "दूसरा दूसरी", "teesra": "तीसरा तीसरी", "pandrah": "पंद्रह", "tees": "तीस", "chalis": "चालीस",
    "pachaas": "पचास", "sixty": "साठ", "restaurant": "रेस्टोरेंट रेस्टोरेन्ट",
}  # fmt: skip
"""What speech recognition returns for Hindi. Whole words only, so a short one never matches inside a longer one."""

_FROM_DEVANAGARI = {
    unicodedata.normalize("NFKC", word): latin for latin, words in DEVANAGARI.items() for word in words.split()
}
_RESPELL = {other: word for word, others in SPELLINGS.items() for other in others.split(", ")}
_RESPELL_PATTERN = re.compile(rf"\b(?:{'|'.join(sorted(map(re.escape, _RESPELL), key=len, reverse=True))})\b")

# ── Numbers ─────────────────────────────────────────────────────────────────

_SMALL = {
    word: value
    for value, words in {
        1: "ek", 2: "two", 3: "three teen", 4: "four chaar", 5: "five paanch panch", 6: "six chhe", 7: "seven saat",
        8: "eight aath", 9: "nine nau", 10: "ten das", 11: "eleven gyarah", 12: "twelve barah", 15: "fifteen pandrah",
        20: "twenty bees bis", 25: "pachees pachis", 30: "thirty tees", 40: "forty chalis chaalis", 45: "paintalis",
        50: "fifty pachaas pachas", 60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety",
    }.items()
    for word in words.split()
}  # fmt: skip
_FRACTIONS = {
    "dedh": 1.5,
    "dhai": 2.5,
    "adhai": 2.5,
    "half": 0.5,
    "aadha": 0.5,
    "aadhe": 0.5,
    "aadhi": 0.5,
    "adhe": 0.5,
}
_AND_A_BIT = {"sadhe": 0.5, "sava": 0.25, "sawa": 0.25}  # "sadhe teen" is 3.5
_SCALES = {"sau": 100, "hundred": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "thousand": 1000, "dozen": 12}
_COUNTED = (
    MENU_WORDS
    | OTHER_FOOD
    | {"plate", "plates", "portion", "portions", "log", "logon", "aur", "kar", "more", "minutes", "hours"}
)
_VERB_STEMS = frozenset(
    "kar bhej de hata daal dal laga mangwa manga rehne jaane bana bata la rakh nikal badal khila".split()
)


def _is_number(words: list[str], i: int) -> bool:
    """ "do", "one" and "char" are only sometimes numbers: "do dosa" is two, "order kar do" is not."""
    word, before = words[i], words[i - 1] if i else ""
    after = words[i + 1] if i + 1 < len(words) else ""
    if word == "do":
        return (after in _COUNTED or after in _SCALES) and before not in _VERB_STEMS | {"what", "how", "you", "we", "i"}
    if word == "one":
        return (after in _COUNTED or after in _SCALES) and before not in {"the", "this", "that", "which"}
    return word == "char" and (after in _COUNTED or after in _SCALES)


def _count(word: str) -> int:
    return 2 if word == "do" else _SMALL.get(word, 0)


def _read_numbers(words: list[str]) -> list[str]:
    """Number words to digits: "do sau pachaas" is 250, "sadhe teen sau" 350, "a hundred" 100, "half an" hour 0.5."""
    result: list[str] = []
    i = 0
    while i < len(words):
        total, last, start = 0.0, None, i
        while i < len(words):
            word = words[i]
            if word in _SMALL or _is_number(words, i):
                value = _SMALL.get(word) or {"do": 2, "one": 1, "char": 4}[word]
                if last is not None and not (last >= 20 and value < 10):
                    break  # "do do" is not four
                last = (last or 0) + value
            elif word in _FRACTIONS and last is None:
                last = _FRACTIONS[word]
            elif word in _AND_A_BIT and last is None and i + 1 < len(words) and _count(words[i + 1]):
                last = _count(words[i + 1]) + _AND_A_BIT[word]
                i += 1
            elif word in _SCALES:
                total += (1 if last is None else last) * _SCALES[word]
                last = None
            elif re.fullmatch(r"\d{1,6}", word) and last is None and i + 1 < len(words) and words[i + 1] in _SCALES:
                last = int(word)
            else:
                break
            i += 1
        if i == start:
            result.append(words[i])
            i += 1
        else:
            result.append(f"{total + (last or 0):g}")
    return result


# ── Rewriting ───────────────────────────────────────────────────────────────


def with_breaks(raw: str) -> str:
    """plain(), but commas and full stops stay as a " , ", so "no nuts, biryani please" is not "no nuts biryani"."""
    text = unicodedata.normalize("NFKC", raw).lower()
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    text = re.sub(r"[\u0900-\u097f]+", lambda m: f" {_FROM_DEVANAGARI.get(m[0], m[0])} ", text)
    text = re.sub(r"[’‘`´]", "'", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b|\d\d,)", "", text)  # 2,000
    text = re.sub(r"(?<=\d) ?[-–] ?(?=\d)", " to ", text)  # 200-300
    text = re.sub(r"(?<=\d):(?=\d)", " ", text).replace(":", " is ")  # 8:30, "allergies: nuts"
    text = re.sub(r"\b(\d{1,6}(?:\.\d+)?)k\b", lambda m: f"{float(m[1]) * 1000:g}", text)  # 5k
    text = re.sub(
        r"/-|\b(?:rs|inr|rupees?|rupaye|rupay|rupaiye|rupiye|bucks)\b\.?|(?<=\d)rs\b\.?|\brs\.?(?=\d)", " ₹ ", text
    )
    text = re.sub(r"(?<=\d)(?=[a-z])(?!st\b|nd\b|rd\b|th\b)", " ", text)  # 30min
    text = re.sub(r"(?<!\d)\.|\.(?!\d)|[,;!?|\n()/&]+", lambda m: " and " if m[0] == "&" else " , ", text)
    text = re.sub(r"[^\w₹'.+, ]|_", " ", text)
    text = re.sub(r"[a-z]{5,}", lambda m: _without_typo(m[0]), text)
    text = _RESPELL_PATTERN.sub(lambda m: _RESPELL[m[0]], re.sub(r"\s+", " ", text))
    text = " ".join(_read_numbers(re.sub(r"\ba (?=hundred|thousand|dozen)", "", text).split()))
    text = re.sub(r"\b(?:an|0\.5(?: an)?|(\d{1,6}(?:\.\d+)?)) hours\b", lambda m: f"{_minutes(m)} minutes", text)
    text = re.sub(r"₹ ?(\d+)(?: ₹)?|\b(\d+) ₹", lambda m: f"₹{m[1] or m[2]}", text)
    return re.sub(r"^[ ,]+|[ ,]+$|(?<=,)[ ,]*,", "", text).strip()


_MUST_NOT_MISS = (
    "allergic allergy allergies intolerant intolerance vegetarian eggetarian peanut cashew almond walnut pistachio"
    " hazelnut lactose dairy gluten shellfish shrimp lobster seafood"
).split()


@lru_cache(maxsize=4096)
def _without_typo(word: str) -> str:
    """ "Alergic to penuts" and "vegitarian" must work too. A word is only changed when it is close to one of these."""
    same_start = [known for known in _MUST_NOT_MISS if known[0] == word[0]]
    close = get_close_matches(word.removesuffix("s"), same_start, n=1, cutoff=0.83)
    return close[0] if close and word not in same_start else word


def _minutes(found: re.Match[str]) -> int:
    if found[1]:
        return round(float(found[1]) * 60)
    return 30 if found[0].startswith("0.5") else 60


def names_of(dish_name: str, veg_type: str) -> set[str]:
    """The words a dish can be asked for by. Every vegetarian dish is also "veg", so "veg dosa" is a Masala Dosa."""
    return {*plain(dish_name).split(), *(["veg"] if veg_type == "veg" else [])}


def kind_of(dish_name: str) -> str:
    """As the menu writes it, without anything in brackets: "Veg Thali (Coastal) (Large)" is a "Veg Thali"."""
    return dish_name.split(" (")[0]


def base_name(dish_name: str) -> str:
    """Without the size: "Masala Dosa (Large)" and "Masala Dosa (Combo)" are the same dish."""
    return plain(re.sub(r"\((Regular|Large|Combo|Special)\)", "", dish_name))


def plain(raw: str) -> str:
    """Lower case, one script, one spelling, digits for numbers, ₹300 for every way of writing it."""
    return re.sub(r" ?, ?", " ", with_breaks(raw)).strip()
