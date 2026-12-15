import os
import re
import html
import json
import base64
import random
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

def d(b64: str) -> str:
    return base64.b64decode(b64).decode("utf-8")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

CITIES = {
    "moscow": ["москв", "собянин", "столиц", "мцд", "метро"],
    "odintsovo": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "вязем"],
    "lyubertsy": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин"],
    "khimki": ["химк", "сходн", "шереметьев", "куркин"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск", "опалих", "путилков"],
    "podolsk": ["подольск", "климовск", "щербинк", "домодедов"],
    "mytishchi": ["мытищ", "пироговск", "медведков"],
    "korolev": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков"],
}

CITY_QUERIES = {
    "moscow": ["Москва новости сегодня", "Москва транспорт Собянин новости"],
    "odintsovo": ["Одинцово новости сегодня", "Одинцовский округ Звенигород Голицыно новости"],
    "lyubertsy": ["Люберцы новости сегодня", "городской округ Люберцы Котельники новости"],
    "balashikha": ["Балашиха новости сегодня", "Балашиха Железнодорожный новости"],
    "khimki": ["Химки новости сегодня", "городской округ Химки новости"],
    "krasnogorsk": ["Красногорск новости сегодня", "Красногорск Нахабино новости"],
    "podolsk": ["Подольск новости сегодня", "городской округ Подольск Климовск новости"],
    "mytishchi": ["Мытищи новости сегодня", "городской округ Мытищи новости"],
    "korolev": ["Королёв новости сегодня", "Королев Подмосковье новости"],
}

DIRECT_FEEDS = [
    (d("aHR0cHM6Ly9tb3NyZWd0b2RheS5ydS9yc3Mv"), "Подмосковье сегодня", None),
    (d("aHR0cHM6Ly90YXNzLnJ1L3Jzcy92Mi54bWw="), "ТАСС", "moscow"),
    (d("aHR0cHM6Ly9yc3NleHBvcnQucmJjLnJ1L3JiY25ld3MvbmV3cy8zMC9mdWxsLnJzcw=="), "РБК", "moscow"),
    (d("aHR0cHM6Ly9yaWEucnUvZXhwb3J0L3JzczIvYXJjaGl2ZS9pbmRleC54bWw="), "РИА Новости", "moscow"),
]

CITY_PHOTOS = [
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE1MTMzMjY3Mzg2NzctYjk2NDYwM2IxMzZkP3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE0NDk4MjQ5MTM5MzUtNTlhMTBiOGQyMDAwP3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE0ODA3MTQzNzg0MDgtNjdjZjBkMTNiYzFiP3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE0Nzc5NTk4NTg2MTctNjdmODVjZjRmMWRmP3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE1MTQ1NjUxMzEtZmNlMDgwMWU1Nzg1P3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE0ODY0MDYxNDY5MjYtYzYyN2E5MmFkMWFiP3c9ODAw"),
    d("aHR0cHM6Ly9pbWFnZXMudW5zcGxhc2guY29tL3Bob3RvLTE1MTk1MDEwMjUyNjQtNjViYTE1YTgyMzkwP3c9ODAw"),
]
