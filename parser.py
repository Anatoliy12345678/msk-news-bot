import os
import re
import html
import json
import hashlib
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

CITIES = {
    "Москва (Весь город)": ["москв", "собянин", "столиц", "мцд", "метро"],
    "Одинцово и округ": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "можайск"],
    "Люберцы": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила"],
    "Балашиха": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин"],
    "Химки": ["химк", "сходн", "шереметьев", "куркин"],
    "Красногорск": ["красногорск", "нахабин", "павшинск", "опалих", "путилков"],
    "Подольск": ["подольск", "климовск", "щербинк", "домодедов"],
    "Мытищи": ["мытищ", "пироговск", "медведков"],
    "Королёв": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков"],
}

CITY_QUERIES = {
    "Москва (Весь город)": ["Москва новости сегодня", "Москва транспорт Собянин новости"],
    "Одинцово и округ": ["Одинцово новости сегодня", "Одинцовский округ Звенигород Голицыно новости"],
    "Люберцы": ["Люберцы новости сегодня", "городской округ Люберцы Котельники новости"],
    "Балашиха": ["Балашиха новости сегодня", "Балашиха Железнодорожный новости"],
    "Химки": ["Химки новости сегодня", "городской округ Химки новости"],
    "Красногорск": ["Красногорск новости сегодня", "Красногорск Нахабино новости"],
    "Подольск": ["Подольск новости сегодня", "городской округ Подольск Климовск новости"],
    "Мытищи": ["Мытищи новости сегодня", "городской округ Мытищи новости"],
    "Королёв": ["Королёв новости сегодня", "Королев Подмосковье новости"],
}

DIRECT_FEEDS = [
    ("https://" + "riamo.ru/rss/news.xml", "РИАМО", None),
    ("https://" + "www.mskagency.ru/rss/news.xml", "АГН «Москва»", "Москва (Весь город)"),
    ("https://" + "mosregtoday.ru/rss/", "Подмосковье сегодня", None),
    ("https://" + "tass.ru/rss/v2.xml", "ТАСС", "Москва (Весь город)"),
    ("https://" + "rssexport.rbc.ru/rbcnews/news/30/full.rss", "РБК", "Москва (Весь город)"),
    ("https://" + "ria.ru/export/rss2/archive/index.xml", "РИА Новости", "Москва (Весь город)"),
]


DEFAULT_IMG = "https://" + "unsplash.com"

def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()

def http_post(url: str, payload: list, headers: dict) -> tuple:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")

def clean_text(raw: str) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def extract_image(item, description_raw: str) -> str:
    enclosure = item.find("enclosure")
    if enclosure is not None:
        url = enclosure.attrib.get("url", "")
        if url.startswith("http"):
            return url

    for child in item:
        tag = child.tag.lower()
        if "content" in tag or "thumbnail" in tag:
            url = child.attrib.get("url", "")
            if url.startswith("http"):
                return url

    if description_raw:
        m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', description_raw, re.I)
        if m:
            return m.group(1)
    return ""

def detect_cities(text: str, default_city: str = None) -> list:
    low = text.lower()
    matched = []
    for city, keywords in CITIES.items():
        if city == "Москва (Весь город)":
            continue
        if any(kw in low for kw in keywords):
            matched.append(city)

    if matched:
        return matched
    if default_city:
        return [default_city]
    return ["Москва (Весь город)"]

def fetch_1tv_news() -> list:
    items = []
    try:
        page_text = http_get("https://" + "www.1tv.ru/news").decode("utf-8", errors="ignore")

        links = re.findall(
            r'<a[^>]+href=["\'](/news/\d{4}-\d{2}-\d{2}/[^"\']+)["\'][^>]*>(.*?)</a>',
            page_text,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = "https://1tv.ru" + path
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25:
                continue
            seen.add(full_url)
            items.append({
                "title": title,
                "body": "Главные новости дня — эфир и репортажи Первого канала.",
                "source_name": "Первый канал",
                "source_url": full_url,
                "image_url": DEFAULT_IMG,
                "cities": detect_cities(title, "Москва (Весь город)"),
            })
            if len(items) >= 20:
                break
    except Exception as e:
        print(f"1tv warning: {e}")
    return items
def fetch_rss(url: str, fallback_source: str, default_city: str = None, limit: int = 25) -> list:
    results = []
    try:
        content = http_get(url)
        root = ET.fromstring(content)
        for item in root.findall(".//item")[:limit]:
            title = clean_text(item.findtext("title", ""))
            desc_raw = item.findtext("description", "")
            body = clean_text(desc_raw)
            link = clean_text(item.findtext("link", ""))
            source_el = item.find("source")
            source_name = clean_text(source_el.text) if (source_el is not None and source_el.text) else fallback_source

            if " - " in title and fallback_source == "Новости города":
                parts = title.rsplit(" - ", 1)
                title = parts[0].strip()
                if len(parts[1].strip()) < 35:
                    source_name = parts[1].strip()

            if len(title) < 15 or not link:
                continue

            if not body or body == title:
                body = f"Подробности события читайте в материале источника «{source_name}»."
            elif len(body) > 260:
                body = body[:257].rsplit(" ", 1)[0] + "..."

            results.append({
                "title": title,
                "body": body,
                "source_name": source_name,
                "source_url": link,
                "image_url": extract_image(item, desc_raw),
                "cities": detect_cities(f"{title} {body}", default_city),
            })
    except Exception as e:
        print(f"RSS error ({url}): {e}")
    return results

def push_to_supabase(records: list):
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise RuntimeError("Не заданы SUPABASE_URL или SUPABASE_KEY!")

    endpoint = f"{SUPABASE_URL}/rest/v1/feed_items?on_conflict=external_id"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "resolution=ignore-duplicates,return=minimal",
    }

    total_sent = 0
    for i in range(0, len(records), 50):
        chunk = records[i : i + 50]
        status_code, resp_text = http_post(endpoint, chunk, headers)
        if status_code >= 300:
            print(f"Supabase error {status_code}: {resp_text}")
        else:
            total_sent += len(chunk)
    print(f"Успешно отправлено записей: {total_sent}")

def main():
    all_raw = []
    all_raw.extend(fetch_1tv_news())

    for feed_url, src_name, def_city in DIRECT_FEEDS:
        all_raw.extend(fetch_rss(feed_url, src_name, def_city, limit=30))

    for city, queries in CITY_QUERIES.items():
        for q in queries:
            encoded_q = urllib.parse.quote(q)
            gn_url = "https://" + "news.google.com/rss/search?q=" + encoded_q + "&hl=ru&gl=RU&ceid=RU:ru"

            all_raw.extend(fetch_rss(gn_url, "Новости города", default_city=city, limit=15))

    now_iso = datetime.now(timezone.utc).isoformat()
    records = []
    seen_ids = set()

    for item in all_raw:
        for city in item["cities"]:
            raw_key = f"{city}|{item['title']}"
            ext_id = hashlib.md5(raw_key.encode("utf-8")).hexdigest()
            if ext_id in seen_ids:
                continue
            seen_ids.add(ext_id)
            records.append({
                "external_id": ext_id,
                "type": "news",
                "district": city,

                "title": item["title"],
                "body": item["body"],
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "image_url": item["image_url"] or DEFAULT_IMG,
                "is_approved": True,
                "created_at": now_iso,
            })

    print(f"Собрано уникальных новостей: {len(records)}")
    push_to_supabase(records)

if __name__ == "__main__":
    main()
