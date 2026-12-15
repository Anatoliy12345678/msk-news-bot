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
    (d("aHR0cHM6Ly93d3cubXNrYWdlbmN5LnJ1L3Jzcy9uZXdzLnhtbA=="), "АГН «Москва»", "moscow"),
]

CITY_PHOTOS = [
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czEvODAwLzQ1MA=="),
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czIvODAwLzQ1MA=="),
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czMvODAwLzQ1MA=="),
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czQvODAwLzQ1MA=="),
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czUvODAwLzQ1MA=="),
    d("aHR0cHM6Ly9waWNzdW0ucGhvdG9zL3NlZWQvbXNrbmV3czYvODAwLzQ1MA=="),
]
def http_get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()

def resolve_final_url(url: str) -> str:
    if "https://google.com" not in url:
        return url
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=8) as resp:
            final = resp.geturl()
            if final and "https://google.com" not in final:
                return final
            html_body = resp.read().decode("utf-8", errors="ignore")
            m = re.search(r'data-n-au=["\'](https?://[^"\']+)["\']', html_body)
            if m:
                return m.group(1)
    except Exception:
        pass
    return url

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
        if city == "moscow":
            continue
        if any(kw in low for kw in keywords):
            matched.append(city)
    if matched:
        return matched
    if default_city:
        return [default_city]
    return ["moscow"]

def fetch_1tv_news() -> list:
    items = []
    base_1tv = d("aHR0cHM6Ly93d3cuMXR2LnJ1")
    try:
        page_text = http_get(base_1tv + "/news").decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\'](/news/\d{4}-\d{2}-\d{2}/[^"\']+)["\'][^>]*>(.*?)</a>',
            page_text,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = base_1tv + path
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
                "image_url": random.choice(CITY_PHOTOS),
                "cities": detect_cities(title, "moscow"),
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

            direct_link = resolve_final_url(link)
            results.append({
                "title": title,
                "body": body,
                "source_name": source_name,
                "source_url": direct_link,
                "image_url": extract_image(item, desc_raw),
                "cities": detect_cities(f"{title} {body}", default_city),
            })
    except Exception as e:
        print(f"RSS error ({url}): {e}")
    return results

def fetch_existing_supabase() -> list:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        url = f"{SUPABASE_URL}/rest/v1/feed_items?is_approved=eq.true&order=created_at.desc&limit=500"
        req = urllib.request.Request(
            url,
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception as e:
        print(f"Fetch supabase warning: {e}")
        return []

def push_to_supabase(records: list):
    if not SUPABASE_URL or not SUPABASE_KEY:
        return
    endpoint = f"{SUPABASE_URL}/rest/v1/feed_items"
    headers = {
        "apikey": SUPABASE_KEY,
        "Authorization": f"Bearer {SUPABASE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=minimal",
    }
    for i in range(0, len(records), 50):
        chunk = records[i : i + 50]
        status_code, resp_text = http_post(endpoint, chunk, headers)
        if status_code >= 300:
            print(f"Supabase error {status_code}: {resp_text}")

def main():
    all_raw = []
    all_raw.extend(fetch_1tv_news())

    for feed_url, src_name, def_city in DIRECT_FEEDS:
        all_raw.extend(fetch_rss(feed_url, src_name, def_city, limit=30))

    gn_base = d("aHR0cHM6Ly9uZXdzLmdvb2dsZS5jb20vcnNzL3NlYXJjaD9xPQ==")
    for city, queries in CITY_QUERIES.items():
        for q in queries:
            encoded_q = urllib.parse.quote(q)
            gn_url = f"{gn_base}{encoded_q}&hl=ru&gl=RU&ceid=RU:ru"
            all_raw.extend(fetch_rss(gn_url, "Новости города", default_city=city, limit=12))

    existing_rows = fetch_existing_supabase()
    existing_keys = {f"{r.get('location_id')}|{r.get('title')}" for r in existing_rows}

    now_iso = datetime.now(timezone.utc).isoformat()
    new_records = []

    for item in all_raw:
        for city in item["cities"]:
            raw_key = f"{city}|{item['title']}"
            if raw_key in existing_keys:
                continue
            existing_keys.add(raw_key)
            new_records.append({
                "location_id": city,
                "title": item["title"],
                "body": item["body"],
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "image_url": item["image_url"] or random.choice(CITY_PHOTOS),
                "is_approved": True,
                "created_at": now_iso,
            })

    print(f"Новых новостей: {len(new_records)}")
    if new_records:
        push_to_supabase(new_records)

    combined = new_records + existing_rows
    for row in combined:
        img = str(row.get("image_url") or "")
        if not img or "unsplash.com" in img:
            row["image_url"] = random.choice(CITY_PHOTOS)

    with open("feed.json", "w", encoding="utf-8") as f:
        json.dump(combined[:600], f, ensure_ascii=False)
    print(f"Сохранено в feed.json: {len(combined[:600])}")

if __name__ == "__main__":
    main()
