import os
import re
import urllib.request
import xml.etree.ElementTree as ET
import json

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

HEADERS = {
    "apikey": SUPABASE_KEY,
    "Content-Type": "application/json",
    "Prefer": "return=minimal",
}

CITY_KEYWORDS = {
    "odintsovo": ["одинцов", "голицын", "вязём", "вязем", "звенигород", "кубинк", "барвих"],
    "lyubertsy": ["люберц", "люберец", "котельник", "дзержинск", "лыткарин", "малаховк"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк"],
    "khimki": ["химк", "сходн", "шереметьев"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск"],
    "podolsk": ["подольск", "климовск", "щербинк"],
    "mytishchi": ["мытищ", "пироговск"],
    "korolev": ["королёв", "королев", "юбилейн"],
}

SOURCES = [
    ("https://riamo.ru" + "/rss/", "РИАМО"),
    ("https://moslenta.ru" + "/exports/rss", "Мослента"),
    ("https://m24.ru" + "/rss.xml", "Москва 24"),
    ("https://lenta.ru" + "/rss/news", "Лента.ру"),
]
def clean_html(raw):
    if not raw:
        return ""
    text = re.sub(r"<.*?>", "", raw)
    return " ".join(text.split())[:600]

def detect_city(title, desc):
    full = f"{title} {desc}".lower()
    for city_id, words in CITY_KEYWORDS.items():
        if any(w in full for w in words):
            return city_id
    return "moscow"

def get_existing_urls():
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/feed_items?select=source_url&item_type=eq.news&order=id.desc&limit=500",
        headers={"apikey": SUPABASE_KEY},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {item["source_url"] for item in data if item.get("source_url")}
    except Exception as e:
        print("Ошибка чтения из Supabase:", e)
        return set()

def insert_news(items):
    if not items:
        print("Новых новостей для вставки нет")
        return
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/feed_items",
        data=json.dumps(items).encode("utf-8"),
        method="POST",
        headers=HEADERS,
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        print(f"УСПЕХ! Загружено новостей в базу: {len(items)}, код ответа: {resp.status}")

def fetch_all(existing_urls):
    new_items = []
    for url, source_name in SOURCES:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root = ET.fromstring(xml_data)
            for item in root.findall(".//item")[:20]:
                title = clean_html(item.findtext("title"))
                link = (item.findtext("link") or "").strip()
                desc = clean_html(item.findtext("description"))
                img = ""
                enc = item.find("enclosure")
                if enc is not None and "image" in (enc.attrib.get("type", "")):
                    img = enc.attrib.get("url", "")
                if title and link and link not in existing_urls:
                    existing_urls.add(link)
                    new_items.append({
                        "location_id": detect_city(title, desc),
                        "item_type": "news",
                        "tag": "Новости",
                        "title": title,
                        "body": desc,
                        "image_url": img,
                        "source_name": source_name,
                        "source_url": link,
                        "is_approved": True,
                        "views_count": 48,
                    })
        except Exception as e:
            print(f"Источник {source_name} пропущен: {e}")
    return new_items

if __name__ == "__main__":
    existing = get_existing_urls()
    items = fetch_all(existing)
    insert_news(items)
