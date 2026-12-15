import os
import re
import html
import json
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip()
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()

def u(parts, path=""):
    return "https://" + ".".join(parts) + path

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "ru-RU,ru;q=0.9",
}

CITIES = {
    "moscow": ["москв", "собянин", "столиц", "мцд", "метро"],
    "odintsovo": ["одинцов", "звенигород", "голицын", "кубинк", "барвих", "рублев", "вязем", "жаворонк", "лесной городок"],
    "lyubertsy": ["люберц", "котельник", "дзержинск", "лыткарин", "малаховк", "томила", "октябрьск", "красков"],
    "balashikha": ["балаших", "железнодорожн", "реутов", "салтыковк", "кучин", "заря"],
    "khimki": ["химк", "сходн", "шереметьев", "куркин", "подрезков", "фирсановк"],
    "krasnogorsk": ["красногорск", "нахабин", "павшинск", "опалих", "путилков", "архангельск"],
    "podolsk": ["подольск", "климовск", "щербинк", "домодедов", "львовск", "дубровиц"],
    "mytishchi": ["мытищ", "пироговск", "медведков", "перловк", "тайнинск"],
    "korolev": ["королев", "королёв", "юбилейн", "болшев", "щелков", "щёлков", "фрязин"],
}

CITY_NAMES_RU = {
    "odintsovo": "Одинцово",
    "lyubertsy": "Люберцы",
    "balashikha": "Балашиха",
    "khimki": "Химки",
    "krasnogorsk": "Красногорск",
    "podolsk": "Подольск",
    "mytishchi": "Мытищи",
    "korolev": "Королёв",
}

DIRECT_FEEDS = [
    (u(["mosregtoday", "ru"], "/rss/"), "Подмосковье сегодня", "mo"),
    (u(["riamo", "ru"], "/rss/"), "РИАМО", "mo"),
    (u(["regions", "ru"], "/rss"), "Regions.ru", "mo"),
    (u(["www", "mk", "ru"], "/rss/mosobl/index.xml"), "МК Подмосковье", "mo"),
    (u(["www", "m24", "ru"], "/rss.xml"), "Москва 24", "moscow"),
    (u(["www", "mskagency", "ru"], "/rss/news.xml"), "АГН «Москва»", "moscow"),
    (u(["tass", "ru"], "/rss/v2.xml"), "ТАСС", "moscow"),
    (u(["rssexport", "rbc", "ru"], "/rbcnews/news/30/full.rss"), "РБК", "moscow"),
    (u(["ria", "ru"], "/export/rss2/archive/index.xml"), "РИА Новости", "moscow"),
    (u(["www", "vesti", "ru"], "/vesti.rss"), "Вести.Ru", "moscow"),
    (u(["www", "kp", "ru"], "/rss/allsections.xml"), "Комсомольская правда", "moscow"),
    (u(["aif", "ru"], "/rss/news.php"), "Аргументы и Факты", "moscow"),
    (u(["rg", "ru"], "/xml/index.xml"), "Российская газета", "moscow"),
]
def http_get(url: str, timeout: int = 12) -> tuple:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.geturl(), resp.read()

def fetch_og_image(url: str, current_img: str) -> str:
    if current_img and current_img.startswith("http"):
        return current_img
    try:
        _, raw_bytes = http_get(url, timeout=6)
        page = raw_bytes.decode("utf-8", errors="ignore")
        m_og = re.search(
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\'](https?://[^"\']+)["\']',
            page,
            re.I,
        ) or re.search(
            r'<meta[^>]+content=["\'](https?://[^"\']+)["\'][^>]+property=["\']og:image["\']',
            page,
            re.I,
        )
        if m_og:
            return m_og.group(1)
    except Exception:
        pass
    return ""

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

def detect_cities(text: str, scope: str = "moscow") -> list:
    low = text.lower()
    matched = []
    for city, keywords in CITIES.items():
        if city == "moscow":
            continue
        if any(kw in low for kw in keywords):
            matched.append(city)
    if matched:
        return matched
    if scope == "mo":
        return ["mo_general"]
    return ["moscow"]

def fetch_regions_city(city_id: str, city_ru: str) -> list:
    results = []
    base = u(["regions", "ru"])
    try:
        _, raw_bytes = http_get(f"{base}/{city_id}", timeout=10)
        page = raw_bytes.decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\'](/[^"\']+/news/[^"\']+)["\'][^>]*>(.*?)</a>',
            page,
            re.S | re.I,
        )
        seen = set()
        for path, inner in links:
            full_url = base + path
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25:
                continue
            seen.add(full_url)
            img = fetch_og_image(full_url, "")
            results.append({
                "title": title,
                "body": f"Главные городские события: {city_ru} и округ.",
                "source_name": f"Regions.ru • {city_ru}",
                "source_url": full_url,
                "image_url": img,
                "cities": [city_id],
            })
            if len(results) >= 15:
                break
    except Exception as e:
        print(f"Regions ({city_id}) warning: {e}")
    return results

def fetch_rambler_city(city_id: str, city_ru: str) -> list:
    results = []
    base_r = u(["news", "rambler", "ru"])
    q = urllib.parse.quote(city_ru)
    try:
        _, raw_bytes = http_get(f"{base_r}/search/?query={q}", timeout=10)
        page = raw_bytes.decode("utf-8", errors="ignore")
        links = re.findall(
            r'<a[^>]+href=["\']((?:https?://news\.rambler\.ru)?/[^"\']+/\d+-[^"\']+)["\'][^>]*>(.*?)</a>',
            page,
            re.S | re.I,
        )
        seen = set()
        for href, inner in links:
            full_url = href if href.startswith("http") else (base_r + href)
            if full_url in seen:
                continue
            title = clean_text(inner)
            if len(title) < 25:
                continue
            seen.add(full_url)
            img = fetch_og_image(full_url, "")
            results.append({
                "title": title,
                "body": f"Новости и происшествия: {city_ru}.",
                "source_name": "Рамблер/новости",
                "source_url": full_url,
                "image_url": img,
                "cities": [city_id],
            })
            if len(results) >= 12:
                break
    except Exception as e:
        print(f"Rambler ({city_ru}) warning: {e}")
    return results
def fetch_1tv_news() -> list:
    items = []
    base_1tv = u(["www", "1tv", "ru"])
    try:
        _, raw_bytes = http_get(base_1tv + "/news", timeout=12)
        page_text = raw_bytes.decode("utf-8", errors="ignore")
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
            og_img = fetch_og_image(full_url, "")
            items.append({
                "title": title,
                "body": "Главные новости дня — эфир и репортажи Первого канала.",
                "source_name": "Первый канал",
                "source_url": full_url,
                "image_url": og_img,
                "cities": detect_cities(title, "moscow"),
            })
            if len(items) >= 15:
                break
    except Exception as e:
        print(f"1tv warning: {e}")
    return items

def fetch_rss(url: str, fallback_source: str, scope: str = "moscow", limit: int = 50) -> list:
    results = []
    try:
        _, content = http_get(url, timeout=12)
        root = ET.fromstring(content)
        for item in root.findall(".//item")[:limit]:
            title = clean_text(item.findtext("title", ""))
            desc_raw = item.findtext("description", "")
            body = clean_text(desc_raw)
            link = clean_text(item.findtext("link", ""))
            source_el = item.find("source")
            source_name = clean_text(source_el.text) if (source_el is not None and source_el.text) else fallback_source

            if len(title) < 15 or not link:
                continue

            if not body or body == title:
                body = f"Подробности события читайте в материале источника «{source_name}»."
            elif len(body) > 260:
                body = body[:257].rsplit(" ", 1)[0] + "..."

            cities = detect_cities(f"{title} {body}", scope)
            rss_img = extract_image(item, desc_raw)
            if not rss_img and cities != ["moscow"]:
                rss_img = fetch_og_image(link, "")

            results.append({
                "title": title,
                "body": body,
                "source_name": source_name,
                "source_url": link,
                "image_url": rss_img,
                "cities": cities,
            })
    except Exception as e:
        print(f"RSS error ({url}): {e}")
    return results

def fetch_ads_from_supabase() -> list:
    if not SUPABASE_URL or not SUPABASE_KEY:
        return []
    try:
        url = f"{SUPABASE_URL}/rest/v1/feed_items?is_approved=eq.true&item_type=eq.ad&order=created_at.desc&limit=100"
        req = urllib.request.Request(
            url,
            headers={
                "apikey": SUPABASE_KEY,
                "Authorization": f"Bearer {SUPABASE_KEY}",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            return json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return []

def main():
    all_raw = []
    all_raw.extend(fetch_1tv_news())

    for feed_url, src_name, scope in DIRECT_FEEDS:
        all_raw.extend(fetch_rss(feed_url, src_name, scope, limit=60))

    for city_id, city_ru in CITY_NAMES_RU.items():
        all_raw.extend(fetch_regions_city(city_id, city_ru))
        all_raw.extend(fetch_rambler_city(city_id, city_ru))

    existing_ads = fetch_ads_from_supabase()
    seen_keys = set()
    now_iso = datetime.now(timezone.utc).isoformat()
    by_city = {c: [] for c in CITIES}
    mo_pool = []

    for item in all_raw:
        for city in item["cities"]:
            rec = {
                "location_id": city,
                "title": item["title"],
                "body": item["body"],
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "image_url": item["image_url"] or "",
                "is_approved": True,
                "created_at": now_iso,
            }
            if city == "mo_general":
                mo_pool.append(rec)
                continue
            raw_key = f"{city}|{item['title']}"
            if raw_key in seen_keys:
                continue
            seen_keys.add(raw_key)
            by_city[city].append(rec)

    for idx, city in enumerate(CITY_NAMES_RU.keys()):
        if len(by_city[city]) < 12 and mo_pool:
            chunk = mo_pool[idx::len(CITY_NAMES_RU)] + mo_pool
            for m_item in chunk:
                if len(by_city[city]) >= 15:
                    break
                raw_key = f"{city}|{m_item['title']}"
                if raw_key in seen_keys:
                    continue
                seen_keys.add(raw_key)
                copy_rec = dict(m_item)
                copy_rec["location_id"] = city
                by_city[city].append(copy_rec)

    news_records = []
    for city, items in by_city.items():
        print(f"Город {city}: {len(items)} новостей")
        news_records.extend(items[:60])

    combined = existing_ads + news_records
    with open("feed.json", "w", encoding="utf-8") as f:
        json.dump(combined, f, ensure_ascii=False)
    print(f"Всего сохранено в feed.json: {len(combined)}")

if __name__ == "__main__":
    main()
