import os
import re
import urllib.request
import xml.etree.ElementTree as ET
import json

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

FEEDS = [
    ("moscow", "https://riamo.ru" + "/rss/", "РИАМО"),
    ("moscow", "https://moslenta.ru" + "/exports/rss", "Мослента"),
    ("odintsovo", "https://regions.ru" + "/odintsovo/rss", "Regions.ru Одинцово"),
    ("lyubertsy", "https://regions.ru" + "/lyubertsy/rss", "Regions.ru Люберцы"),
    ("balashikha", "https://regions.ru" + "/balashikha/rss", "Regions.ru Балашиха"),
    ("khimki", "https://regions.ru" + "/khimki/rss", "Regions.ru Химки"),
    ("krasnogorsk", "https://regions.ru" + "/krasnogorsk/rss", "Regions.ru Красногорск"),
    ("podolsk", "https://regions.ru" + "/podolsk/rss", "Regions.ru Подольск"),
    ("mytishchi", "https://regions.ru" + "/mytishchi/rss", "Regions.ru Мытищи"),
    ("korolev", "https://regions.ru" + "/korolev/rss", "Regions.ru Королёв"),
]

def clean_html(raw):
    if not raw:
        return ""
    text = re.sub(r"<.*?>", "", raw)
    return " ".join(text.split())[:600]

def get_existing_urls():
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/feed_items?select=source_url&item_type=eq.news&order=id.desc&limit=500",
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {item["source_url"] for item in data if item.get("source_url")}
    except Exception as e:
        print("Ошибка чтения базы:", e)
        return set()

def insert_news(items):
    if not items:
        return
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/feed_items",
        data=json.dumps(items).encode("utf-8"),
        method="POST",
        headers={
            "apikey": SUPABASE_KEY,
            "Authorization": f"Bearer {SUPABASE_KEY}",
            "Content-Type": "application/json",
            "Prefer": "return=minimal",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        print(f"Добавлено новостей: {len(items)}, статус: {resp.status}")

def fetch_rss(location_id, url, source_name, existing_urls):
    new_items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        for item in root.findall(".//item")[:8]:
            title = clean_html(item.findtext("title"))
            link = (item.findtext("link") or "").strip()
            desc = clean_html(item.findtext("description"))
            img = ""
            enclosure = item.find("enclosure")
            if enclosure is not None and "image" in (enclosure.attrib.get("type", "")):
                img = enclosure.attrib.get("url", "")
            if title and link and link not in existing_urls:
                existing_urls.add(link)
                new_items.append({
                    "location_id": location_id,
                    "item_type": "news",
                    "tag": "Новости",
                    "title": title,
                    "body": desc,
                    "image_url": img,
                    "source_name": source_name,
                    "source_url": link,
                    "is_approved": True,
                    "views_count": 45,
                })
    except Exception as e:
        print(f"Пропуск {source_name}: {e}")
    return new_items

if __name__ == "__main__":
    existing = get_existing_urls()
    all_new = []
    for loc_id, rss_url, src in FEEDS:
        all_new.extend(fetch_rss(loc_id, rss_url, src, existing))
    insert_news(all_new)
