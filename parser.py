import os
import re
import html
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone


SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

# Сколько верхних новостей каждого города обогащаем картинкой.
ENRICH_LIMIT = 20


def u(parts, path=""):
    return "https://" + ".".join(parts) + path


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}


CITIES = {
    "moscow": ["москв", "собянин", "столиц", "мцд", "метро"],
    "odintsovo": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "вязем", "жаворонк", "лесной городок", "трехгорк", "трёхгорк"],
    "lyubertsy": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила", "октябрьск", "красков"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин", "заря", "павлин"],
    "khimki": ["химк", "сходн", "шереметьев", "куркин", "подрезков", "фирсановк", "левобережн"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск", "опалих", "путилков", "архангельск", "ильинск"],
    "podolsk": ["подольск", "климовск", "щербинк", "домодедов", "львовск", "дубровиц", "кузнечик"],
    "mytishchi": ["мытищ", "пироговск", "медведков", "перловк", "тайнинск", "вешк"],
    "korolev": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков", "фрязин", "мытищинск"],
    # Города России
    "spb": ["санкт-петербург",
